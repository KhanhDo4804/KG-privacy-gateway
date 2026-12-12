"""Published projections for the M&A due-diligence flow. Read-only; no answer key is opened here.

Inputs are the census the simulated company sends (the L2 release, fully masked), the buyer's public KG and the
aggregate summary written by `python -m risk_engine deal`. Every file is checked against the hash the
summary recorded, so the page cannot mix a summary with another release.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path

from company_rag.v3_dataset import legacy_data_path
from .service import DataError, edge_id


DEAL_RELATIVE = Path("data/public/company_deal")
EXPOSURES = ("none", "low", "mid", "high")
STAGES = ("before", "after")
PER_ANCHOR = 5
MAX_PROFILES = 24
TOP_SCORES = 8
SOURCE_MISSING = "Chưa có bản chiếu công khai của công ty giả lập v3.1 (bản L2 và KG công khai)."


def _read(path: Path, digest: str | None = None, *, missing: str = "Bản chiếu thẩm định chưa sẵn sàng.") -> dict:
    try:
        raw = path.read_bytes()
    except OSError:
        raise DataError(missing + " Chạy `python -m risk_engine deal` trong vùng tin cậy.", 503) from None
    if digest is not None and sha256(raw).hexdigest() != digest:
        raise DataError("Tệp chiếu không khớp mã băm trong bản tổng hợp. Hãy chạy lại `python -m risk_engine deal`.", 503)
    try:
        return json.loads(raw)
    except ValueError:
        raise DataError(missing, 503) from None


def common_neighbours(release: dict, public: dict) -> tuple[dict, dict, dict]:
    """Adjacency of both sides and, for every masked key, how many anchors it shares with each profile.

    `reach[anchor]` lists `(profile, edge)` for public profiles next to that anchor.
    """
    masked = {row["id"] for row in release["nodes"] if row["key_role"] == "masked"}
    people = {row["id"] for row in public["nodes"] if row["type"] == "public_person"}
    own = defaultdict(list)
    for head, relation, tail in map(tuple, release["triples"]):
        # Facts about a person hang off their own key; an edge into the key (someone reports to them)
        # never meets a public profile, so the view keeps the outgoing side only.
        if head in masked:
            own[head].append((head, relation, tail))
    reach = defaultdict(list)
    for head, relation, tail in map(tuple, public["triples"]):
        if head in people and tail not in people:
            reach[tail].append((head, (head, relation, tail)))
        elif tail in people and head not in people:
            reach[head].append((tail, (head, relation, tail)))
    scores = {}
    for key in masked:
        anchors = {tail for _, _, tail in own[key]}
        scores[key] = Counter(person for anchor in anchors for person in {item[0] for item in reach.get(anchor, ())})
    return own, reach, scores


def default_order(scores: dict) -> list[str]:
    """Masked keys ordered by how clearly Common Neighbors separates its first profile from the second.

    This reads the two public graphs only; it says nothing about whether the first profile is correct.
    """
    def margin(key):
        top = scores[key].most_common(2)
        first = top[0][1] if top else 0
        second = top[1][1] if len(top) > 1 else 0
        return (-(first - second), -first, key)
    return sorted(scores, key=margin)


def graph_view(release: dict, public: dict, sensitive: set[str], focus: str | None = None, *, prepared=None) -> dict:
    own, reach, scores = prepared or common_neighbours(release, public)
    order = default_order(scores)
    if focus is not None and focus not in scores:
        raise DataError("Mã đã masking không thuộc bản phát hành.", 404)
    target = focus or order[0]
    labels = {row["id"]: row for row in release["nodes"]}
    labels.update({row["id"]: row for row in public["nodes"]})
    score = scores[target]

    def anchor_of(edge):
        return edge[2]

    def anchor_rank(edge):
        anchor = anchor_of(edge)
        degree = len(reach.get(anchor, ()))
        return (degree == 0, edge[1] in sensitive, degree, edge)

    edges = sorted(set(own[target]), key=anchor_rank)
    shared = [anchor_of(edge) for edge in edges if reach.get(anchor_of(edge))]
    shown_people = []
    for anchor in dict.fromkeys(shared):
        people = sorted({person for person, _ in reach[anchor]}, key=lambda person: (-score[person], person))
        for person in people[:PER_ANCHOR]:
            if person not in shown_people:
                shown_people.append(person)
    shown_people = sorted(shown_people, key=lambda person: (-score[person], person))[:MAX_PROFILES]
    visible = set(shown_people)
    public_edges = [edge for anchor in dict.fromkeys(shared) for person, edge in sorted(reach[anchor])
                    if person in visible]
    subset = {target} | {node for edge in edges for node in (edge[0], edge[2])} | visible

    def role(key):
        row = labels[key]
        if row.get("key_role") == "masked":
            return "masked"
        return "public" if row["type"] == "public_person" else "context"

    nodes = [{"id": key, "label": labels[key]["label"], "type": labels[key]["type"], "role": role(key)}
             for key in sorted(subset)]
    rendered = [{"id": edge_id(edge), "source": edge[0], "target": edge[2], "relation": edge[1], "label": edge[1],
                 "misfiled": False, "sensitive": edge[1] in sensitive, "side": side}
                for side, group in (("release", edges), ("public", public_edges)) for edge in group]
    top = [{"id": person, "label": labels[person]["label"], "shared": shared_count}
           for person, shared_count in sorted(score.items(), key=lambda item: (-item[1], item[0]))[:TOP_SCORES]]
    return {
        "focus": target, "targets": order, "schema_flags": 0, "focus_flags": 0,
        "graph": {"nodes": nodes, "edges": rendered},
        "graph_counts": {"shown_nodes": len(subset), "shown_edges": len(rendered),
                         "truncated": len(visible) < len(score)},
        "released_anchors": len({anchor_of(edge) for edge in edges}),
        "shared_anchors": len(set(shared)),
        "profiles_sharing": len(score),
        "common_neighbors": top,
    }


class DealViews:
    def __init__(self, root: Path):
        self.root = Path(root)
        self.deal = self.root / DEAL_RELATIVE
        self.source = legacy_data_path(self.root, "public", "company_v3_1")

    def seeds(self) -> list[int]:
        if not self.deal.is_dir():
            return []
        return sorted(int(folder.name) for folder in self.deal.iterdir()
                      if folder.name.isdigit() and (folder / "summary.json").is_file())

    def summary(self, seed: int) -> dict:
        if seed not in self.seeds():
            raise DataError("Chưa có kết quả thẩm định cho seed này.", 404)
        return _read(self.deal / str(seed) / "summary.json")

    def release(self, seed: int, stage: str, summary: dict) -> dict:
        files = summary["files"]
        if stage == "after":
            return _read(self.deal / str(seed) / "release_after.json", files["release_after"])
        return _read(self.source / str(seed) / "release" / f"{summary['level']}.json", files["release"], missing=SOURCE_MISSING)

    def public(self, seed: int, exposure: str, summary: dict) -> dict:
        return _read(self.source / str(seed) / "public_web" / f"{exposure}.json", summary["files"]["public_web"][exposure],
                     missing=SOURCE_MISSING)

    def graph(self, seed: int, exposure: str, stage: str, focus: str | None = None) -> dict:
        if exposure not in EXPOSURES or stage not in STAGES:
            raise DataError("Mức công khai hoặc giai đoạn không hợp lệ.", 422)
        summary = self.summary(seed)
        prepared = self._prepared(seed, exposure, stage, summary["files"]["release"], summary["files"]["release_after"])
        release, public, structures = prepared
        view = graph_view(release, public, set(summary["scope"]["sensitive"]), focus, prepared=structures)
        return {**view, "seed": seed, "exposure": exposure, "stage": stage}

    @lru_cache(maxsize=16)
    def _prepared(self, seed, exposure, stage, release_digest, after_digest):
        # The digests are part of the cache key, so a rerun of the offline step is picked up.
        summary = self.summary(seed)
        release = self.release(seed, stage, summary)
        public = self.public(seed, exposure, summary)
        return release, public, common_neighbours(release, public)

"""Merge the fully masked release with the attacker's public KG and match their edges.

The release is rebuilt from the simulated source in the same way as **Masking hết**. The public KG is the
published `public_web/mid.json`. Nothing here opens an answer key: the page shows which public profiles share
edges with a masked key, never whether a profile is the same person.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from functools import lru_cache
from hashlib import sha256
from pathlib import Path

from company_rag.two_key_dataset import PLAN

from .masking import RELEASE_FILES, _mask_graph
from .service import DataError, edge_id
from .two_key_public import read_checked


SEED = "4242"
EXPOSURE = "mid"
CASES = 3
RANKING = 5
# A case is shown only when its first profile has at least this many more matched edges than the second.
MIN_GAP = 4

Triple = tuple[str, str, str]


def _people_edges(triples, people):
    """Edges between one person node (ANO_ or PUB_) and one value node, keyed by the person."""
    own = defaultdict(set)
    for head, relation, tail in map(tuple, triples):
        if head in people and tail not in people:
            own[head].add((head, relation, tail))
        elif tail in people and head not in people:
            own[tail].add((head, relation, tail))
    return own


def _value(edge: Triple, person: str) -> str:
    return edge[2] if edge[0] == person else edge[0]


def match_edges(release_own, public_own):
    """For every masked key, the public profiles whose edges share relation and value with it.

    Each matched pair `(ANO_, r, v)` and `(PUB_, r, v)` is a path through one intermediate node `v` in the
    merged graph. The count is a similarity, not a probability.
    """
    index = defaultdict(list)
    for profile, edges in public_own.items():
        for edge in edges:
            index[edge[1], _value(edge, profile)].append((profile, edge))
    matches = {}
    for key, edges in release_own.items():
        found = defaultdict(list)
        for edge in sorted(edges):
            for profile, public_edge in index.get((edge[1], _value(edge, key)), ()):
                found[profile].append((edge, public_edge))
        matches[key] = found
    return matches


def _ranking(found):
    return sorted(found, key=lambda profile: (-len(found[profile]), profile))


def _gap(found):
    counts = [len(found[profile]) for profile in _ranking(found)[:2]] + [0, 0]
    return counts[0] - counts[1]


def case_order(matches, release_own, public_own):
    """Masked keys with a clear first profile, smallest pictures first. Reads both graphs only.

    The size uses the top two profiles that determine the gap to keep the case order stable.
    """
    def size(key):
        shown = _ranking(matches[key])[:2]
        return len(release_own[key]) + sum(len(public_own[profile]) for profile in shown)

    clear = [key for key in matches if matches[key] and _gap(matches[key]) >= MIN_GAP]
    return sorted(clear, key=lambda key: (size(key), -_gap(matches[key]), key))


def _view(focus, edges, roles, labels, types, sensitive, side_of):
    ids = {focus} | {node for edge in edges for node in (edge[0], edge[2])}
    return {
        "focus": focus, "targets": [focus], "schema_flags": 0, "focus_flags": 0,
        "graph": {
            "nodes": [{"id": key, "label": labels.get(key, key), "type": types.get(key, ""), "role": roles(key)}
                      for key in sorted(ids)],
            "edges": [{"id": edge_id(edge), "source": edge[0], "target": edge[2], "relation": edge[1],
                       "label": edge[1], "misfiled": False, "sensitive": edge[1] in sensitive, "side": side_of(edge)}
                      for edge in sorted(edges)],
        },
        "graph_counts": {"shown_nodes": len(ids), "shown_edges": len(edges), "truncated": False},
    }


@lru_cache(maxsize=2)
def _preview(root: str, public_digest: str, plan_digest: str) -> dict:
    if sha256(PLAN.read_bytes()).hexdigest() != plan_digest:
        raise DataError("Kế hoạch sinh dữ liệu đã đổi so với KG công khai. Hãy chuẩn bị lại dữ liệu offline.", 409)
    source, release, _, classes, manifest = _mask_graph("full")
    if str(manifest["seed"]) != SEED:
        raise DataError("Seed của bản che hết không khớp KG công khai.", 409)
    public = read_checked(Path(root), f"{SEED}/public_web/{EXPOSURE}.json", public_digest)
    sensitive = {relation for relation, kind in classes.items() if kind == "sensitive"}

    release_nodes = {row["id"]: row for row in release["nodes"]}
    public_nodes = {row["id"]: row for row in public["nodes"]}
    masked = {key for key, row in release_nodes.items() if row["key_role"] == "masked"}
    profiles = {key for key, row in public_nodes.items() if row["type"] == "public_person"}
    catalog = {row["id"]: row for row in source["entities"]}
    labels = {key: row["label"] for key, row in public_nodes.items() if key not in profiles}
    labels.update({key: row["label"] for key, row in catalog.items()})
    types = {key: row["type"] for key, row in public_nodes.items()} | {key: row["type"] for key, row in release_nodes.items()}

    release_triples = set(map(tuple, release["triples"]))
    public_triples = set(map(tuple, public["triples"]))
    release_values = set(release_nodes) - masked
    public_values = set(public_nodes) - profiles
    shared_values = release_values & public_values
    merged_nodes = set(release_nodes) | set(public_nodes)
    if masked & profiles:
        raise DataError("Mã ANO_ trùng mã hồ sơ công khai.", 409)

    release_own = _people_edges(release_triples, masked)
    public_own = _people_edges(public_triples, profiles)
    matches = match_edges(release_own, public_own)
    order = case_order(matches, release_own, public_own)

    def role(key):
        if key in masked:
            return "masked"
        return "public" if key in profiles else "context"

    def side(edge):
        return "public" if edge in public_triples else "release"

    cases = []
    for key in order[:CASES]:
        found = matches[key]
        chosen = _ranking(found)[:RANKING]
        public_edges = {edge for profile in chosen for edge in public_own[profile]}
        matched_public_edges = {edge for profile in chosen for _, edge in found[profile]}
        cases.append({
            "focus": key,
            "candidates": len(found),
            "sensitive": sorted(labels.get(_value(edge, key), _value(edge, key))
                                for edge in release_own[key] if edge[1] in sensitive),
            "ranking": [{"id": profile, "matched": len(found[profile]),
                         "relations": dict(Counter(edge[1] for edge, _ in found[profile]))}
                        for profile in chosen],
            "release": _view(key, release_own[key], role, labels, types, sensitive, side),
            "public": _view(chosen[0], public_edges, role, labels, types, sensitive, side),
            "match": _view(key, release_own[key] | matched_public_edges, role, labels, types, sensitive, side),
        })

    return {
        "seed": int(SEED), "public_exposure": EXPOSURE,
        "release_sha256": manifest["files"][RELEASE_FILES["full"]]["sha256"], "public_sha256": public_digest,
        "merge": {
            "release": {"nodes": len(release_nodes), "triples": len(release_triples), "people": len(masked),
                        "values": len(release_values)},
            "public": {"nodes": len(public_nodes), "triples": len(public_triples), "people": len(profiles),
                       "values": len(public_values)},
            "merged": {"nodes": len(merged_nodes), "triples": len(release_triples | public_triples),
                       "people": len(masked) + len(profiles), "values": len(release_values | public_values)},
            "shared_values": len(shared_values),
            "duplicate_triples": len(release_triples & public_triples),
            "shared_by_type": dict(sorted(Counter(types[key] for key in shared_values).items(),
                                          key=lambda row: (-row[1], row[0]))),
            "matched_keys": sum(1 for key in masked if matches.get(key)),
            "matched_pairs": sum(len(found) for found in matches.values()),
            "matched_edges": sum(len(pairs) for found in matches.values() for pairs in found.values()),
        },
        "cases": cases,
    }


def full_mask_match(root, catalog) -> dict:
    dataset = catalog["datasets"].get(SEED)
    digest = (dataset or {}).get("public_hashes", {}).get(EXPOSURE)
    if not dataset or not digest or "plan_sha256" not in dataset:
        raise DataError("Chưa có KG công khai mức vừa cho seed 4242. Hãy chuẩn bị dữ liệu offline.", 503)
    return _preview(str(root), digest, dataset["plan_sha256"])

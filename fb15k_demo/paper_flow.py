"""Build fixed layouts and stepwise replays of the published FB15k demo cases."""
from __future__ import annotations

from collections import defaultdict
import hashlib
import json
import math
from pathlib import Path
import random
import shutil
import subprocess
from tempfile import NamedTemporaryFile

import numpy as np

from .baselines import METHODS, STRUCTURAL, structural_scores
from .common import CORPORA, DEMO, ROOT, SEED, corpus_path, load_upstream, read_json, sha256, triples

LAYOUT = Path(__file__).with_name("layout")
COLORS = {"masked_person": "#aa76ff", "person": "#64d9ee", "entity": "#7194aa"}


def json_bytes(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()


def save(path, raw):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        pending = Path(handle.name)
    try:
        pending.write_bytes(raw)
        pending.replace(path)
    finally:
        pending.unlink(missing_ok=True)
    return hashlib.sha256(raw).hexdigest()


def entities(folder):
    with (folder / "entities.jsonl").open(encoding="utf-8") as handle:
        return {row["id"]: row["kind"] for row in map(json.loads, handle)}


def layout(nodes, edges, output):
    graph = {
        "nodes": [{"id": n["id"], "fill": COLORS[n["kind"]], "size": 8} for n in nodes],
        "edges": [{key: e[key] for key in ("id", "source", "target")} for e in edges],
    }
    raw = json_bytes(graph)
    graph_hash = hashlib.sha256(raw).hexdigest()
    runtime = ROOT / "tmp/node-runtime/runtime.json"
    node = Path(read_json(runtime)["directory"]) / "node.exe" if runtime.exists() else None
    if not node or not node.is_file():
        node = shutil.which("node")
    if not node or not (LAYOUT / "node_modules/d3-force-3d").is_dir():
        raise RuntimeError("Cần Node.js và các gói layout: npm ci --prefix fb15k_demo/layout")
    result = subprocess.run([str(node), str(LAYOUT / "overview.mjs")], input=raw, capture_output=True)
    if result.returncode:
        raise RuntimeError(result.stderr.decode("utf-8", errors="replace"))
    relative = f"layouts/{graph_hash}.json"
    return {"sample_sha256": graph_hash, "file": relative, "sha256": save(output / relative, result.stdout)}


def build_overview(demo, cases, output):
    folder = demo / "corpora/15"
    kinds = entities(folder)
    edges = list(triples(folder / "triples.tsv"))
    adj = defaultdict(set)
    for head, _, tail in edges:
        adj[head].add(tail)
        adj[tail].add(head)
    rng = random.Random(SEED)
    ids = []
    for case in cases:
        root = case["target"]
        first = sorted(adj[root])
        rng.shuffle(first)
        second = sorted(set().union(*(adj[n] for n in first)) - set(first) - {root})
        rng.shuffle(second)
        ids.extend([root, *first[:24], *second[:48]])
    ids.extend(sorted((n for n in kinds if kinds[n] == "entity"), key=lambda n: (-len(adj[n]), n))[:16])
    ids = list(dict.fromkeys(ids))
    rest = sorted(set(kinds) - set(ids))
    rng.shuffle(rest)
    ids = (ids + rest)[:1000]
    if len(ids) != 1000:
        raise ValueError("Corpus 15 không đủ 1.000 node cho mẫu UI0b")
    nodes = [{"id": n, "label": n, "kind": kinds[n]} for n in ids]
    selected = set(ids)
    induced = [{"id": f"e{i}", "source": h, "target": t, "relation": r}
               for i, (h, r, t) in enumerate(edges) if h in selected and t in selected]
    return {"schema": "paper_flow_overview/1", "corpus": "15", "seed": SEED,
            "demo_corpus_sha256": sha256(folder / "triples.tsv"), "nodes": nodes, "edges": induced,
            "layout": layout(nodes, induced, output)}


def ppr_frames(graph, target, upstream, ids, aliases):
    matrix = graph["P_T"]
    frames = []
    for iteration in range(1, 16):
        vector = upstream.compute_ppr_vector(matrix, graph["node_to_id"][target], matrix.shape[0],
                                             0.85, iteration)
        frames.append({"iteration": iteration,
                       "vector_sha256": hashlib.sha256(vector.astype("<f4", copy=False).tobytes()).hexdigest(),
                       "mass": {aliases[n]: float(vector[graph["node_to_id"][n]]) for n in sorted(ids)},
                       "total_mass": float(vector.sum(dtype=np.float64)),
                       "candidate_mass": float(vector[graph["ind_indices"]].sum(dtype=np.float64))})
    return frames


def published_methods(case, record):
    methods = record["methods"]
    if methods != case["methods"] or set(methods) != set(METHODS):
        raise ValueError(f"Kết quả đã công bố khác nhau cho ca {case['id']}")
    allowed = {"prediction", "ranking", "score_margin", "relative_margin", "top_ties",
               "scored_candidates", "population", "sampling_probability"}
    for row in methods.values():
        if set(row) - allowed or any(set(item) != {"candidate", "score"} for item in row["ranking"]):
            raise ValueError("Trường kết quả ngoài schema công khai")
    return {method: {"final": row} for method, row in methods.items()}


def public_cases_15(demo):
    neighbors = defaultdict(set)
    for head, _, tail in triples(demo / "corpora/15/triples.tsv"):
        if head.startswith("MASK_"):
            neighbors[head].add(tail)
        if tail.startswith("MASK_"):
            neighbors[tail].add(head)
    unique, tied = [], []
    with (demo / "corpora/15/attacks.jsonl").open(encoding="utf-8") as handle:
        for record in map(json.loads, handle):
            row = record["methods"]["resource_allocation"]
            target = record["target"]
            count = record["methods"]["common_neighbors"]["scored_candidates"]
            if not (15 <= count <= 60 and 5 <= len(neighbors[target]) <= 12):
                continue
            if row["prediction"] is not None:
                unique.append((-row["relative_margin"], target, record))
            elif row["top_ties"] > 1:
                tied.append((-count, target, record))
    if len(unique) < 2 or not tied:
        raise ValueError("Corpus 15 thiếu ca đủ điều kiện mục 3.5")
    winners = [*sorted(unique, key=lambda item: item[:2])[:2], min(tied, key=lambda item: item[:2])]
    return [{"id": name, "corpus": "15", **record} for name, (_, _, record) in
            zip(("ra_margin_1", "ra_margin_2", "ra_tie_max"), winners)]


def public_evolution(demo, cases):
    evolution = {c["target"]: {rate: [] for rate in CORPORA} for c in cases}
    sources = {}
    for rate in CORPORA:
        path = demo / "corpora" / rate / "triples.tsv"
        sources[rate] = sha256(path)
        for i, (head, relation, tail) in enumerate(triples(path)):
            for endpoint in {head, tail} & evolution.keys():
                evolution[endpoint][rate].append({"id": f"{rate}-e{i}", "source": head,
                                                  "target": tail, "relation": relation})
    return evolution, sources


def curated_replays(demo, rate, cases, evolution, output):
    folder = demo / "corpora" / rate
    kinds = entities(folder)
    hashes = {"attacks_sha256": sha256(folder / "attacks.jsonl"),
              "demo_corpus_sha256": sha256(folder / "triples.tsv")}
    selected = {case["target"] for case in cases}
    with (folder / "attacks.jsonl").open(encoding="utf-8") as handle:
        records = {row["target"]: row for row in map(json.loads, handle) if row["target"] in selected}
    upstream = load_upstream("paper_flow_reference", "baselines/run_non_llm_baselines.py")
    raw = list(triples(corpus_path(rate) / "train.txt"))
    public = list(triples(folder / "triples.tsv"))
    aliases = {}
    for (h, relation, t), (ph, pr, pt) in zip(raw, public, strict=True):
        if relation != pr or aliases.setdefault(h, ph) != ph or aliases.setdefault(t, pt) != pt:
            raise ValueError("Corpus export alignment mismatch")
    graph = upstream.build_graph_structures(raw)
    originals = {alias: n for n, alias in aliases.items() if alias in selected}
    sensitive = load_upstream("paper_mask_rules", "corpus/step2_conditional_mask.py").SENSITIVE_RELATIONS
    index = []
    for case in cases:
        target = case["target"]
        if case["corpus"] != rate or target not in originals or target not in records:
            raise ValueError(f"Thiếu đầu vào cho ca {case['id']}")
        methods = published_methods(case, records[target])

        original = originals[target]
        anchors = graph["neighbors"][original]
        scores = structural_scores(graph, original)
        matrix = graph["P_T"]
        vector = upstream.compute_ppr_vector(matrix, graph["node_to_id"][original], matrix.shape[0], 0.85, 15)
        ppr = sorted(graph["all_ind_nodes"], key=lambda c: (-float(vector[graph["node_to_id"][c]]), c))
        pool = set(scores["common_neighbors"])
        visible = pool.copy()
        if len(pool) > 60:
            visible = set(ppr[:10])
            for name in STRUCTURAL:
                if name == "ppr_pagerank":
                    continue
                values = scores[name]
                visible.update(sorted((c for c in values if values[c] > 0), key=lambda c: (-values[c], c))[:10])
        shown = anchors | visible | set(ppr[:30]) | {original}

        def record_step(method, anchor, updates, details):
            contributions = defaultdict(float)
            hidden = []
            for c, delta in updates:
                if c in visible:
                    contributions[aliases[c]] += delta
                else:
                    hidden.append(delta)
            step = {"anchor": aliases.get(anchor), **details,
                    "contributions": [{"candidate": c, "delta": contributions[c]} for c in sorted(contributions)],
                    "hidden": {"count": len(hidden), "total": math.fsum(hidden)}}
            methods[method].setdefault("steps", []).append(step)

        structural_scores(graph, original, record_step)
        methods["ppr_pagerank"].update(alpha=0.85, iterations=15,
            frames=ppr_frames(graph, original, upstream, shown, aliases))
        for method in ("random_global", "random_2hop"):
            methods[method]["population"] = methods[method]["final"]["population"]
            methods[method]["steps"] = [{"population": methods[method]["final"]["population"]}]
        edges = [{"id": f"{rate}-e{i}", "source": aliases[h], "target": aliases[t],
                  "relation": r, "sensitive": r in sensitive}
                 for i, (h, r, t) in enumerate(raw) if h in shown and t in shown
                 and (h in anchors or t in anchors)]
        nodes = []
        for n in sorted(shown, key=aliases.__getitem__):
            degree = graph["degree"][n]
            nodes.append({"id": aliases[n], "label": aliases[n], "kind": kinds[aliases[n]],
                          "degree": degree, "hub": n in anchors and degree > 100,
                          "person_count": sum(kinds[aliases[c]] in {"person", "masked_person"}
                                              for c in graph["neighbors"][n])})
        trace = {"schema": "paper_flow_trace/1", "target": target, "corpus": rate, **hashes,
                 "display": {"candidate_limit": 60, "hub_degree_threshold": 100,
                             "candidates": sorted(aliases[c] for c in visible),
                             "ppr_candidates": [aliases[c] for c in ppr[:30]]},
                 "evolution": evolution[target],
                 "subgraph": {"nodes": nodes, "edges": edges, "layout": layout(nodes, edges, output)},
                 "methods": methods}
        relative = f"{rate}/{target}.json"
        index.append({"id": case["id"], "target": target, "corpus": rate, "file": relative,
                      "sha256": save(output / relative, json_bytes(trace))})
    return index


def build_paper_flow(output=None):
    output = output or DEMO / "paper_flow"
    cases = read_json(DEMO / "cases.json")["cases"]
    overview = build_overview(DEMO, cases, output)
    overview_hash = save(output / "overview.json", json_bytes(overview))
    cases_15 = public_cases_15(DEMO)
    evolution, sources = public_evolution(DEMO, [*cases, *cases_15])
    manifest = {"schema": "paper_flow_manifest/1", "seed": SEED,
                "selection": {"05": "Giữ các ca công bố trong cases.json theo thứ tự gốc.",
                              "15": "Lọc 15–60 ứng viên CN dương và 5–12 láng giềng phân biệt. Lấy hai ca RA dự đoán duy nhất theo relative margin giảm dần và một ca RA hòa hạng đầu theo số ứng viên dương giảm dần. Phá hòa theo mã MASK tăng dần."},
                "sampling_note": "Ca chọn có chủ đích để minh họa, không phải mẫu đại diện.",
                "evolution_corpus_sha256": sources,
                "cases_sha256": sha256(DEMO / "cases.json"),
                "overview": {"file": "overview.json", "sha256": overview_hash},
                "cases": [*curated_replays(DEMO, "05", cases, evolution, output),
                          *curated_replays(DEMO, "15", cases_15, evolution, output)]}
    save(output / "manifest.json", json_bytes(manifest))
    return manifest

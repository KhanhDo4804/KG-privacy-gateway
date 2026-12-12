"""Serve the verified public paper-flow release and the live scoring demo."""
from collections import Counter
import hashlib
import json
from pathlib import Path
from types import ModuleType
from typing import Literal, get_args

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from fb15k_demo.baselines import rank_scores, structural_scores
from fb15k_demo.common import SEED, load_upstream

from .service import DataError


MANIFEST_SHA256 = "7265e117c0475e88b9accddb6e75c50293907d6430b569777963fc430274bd99"
PROFILE_CASE = {
    "id": "education_health",
    "corpus": "15",
    "target": "MASK_043E7E05D0B35838",
    "label": "Học vấn và sức khỏe",
}
PROFILE_ATTACKS_SHA256 = "2228096d6767f9642cfdcb4caf6d18a2f561b78b7487e848ae8dbfb5d1fee894"
DEMO_CASES = ("ra_margin_2", PROFILE_CASE["id"])
DemoMethod = Literal[
    "common_neighbors", "jaccard", "adamic_adar", "resource_allocation", "weighted_anchor", "ppr_pagerank",
    "random_global", "random_2hop", "relation_path",
]
RANDOM_METHODS = {"random_global", "random_2hop"}
PPR_ALPHA = 0.85
PPR_ITERATIONS = 15
PROFILE_RELATIONS = (
    "/people/person/profession",
    "/education/educational_institution/students_graduates./education/education/student",
    "/people/person/employment_history./business/employment_tenure/company",
    "/people/person/place_of_birth",
    "/people/person/nationality",
)


class DemoCaseRequest(BaseModel):
    case_id: str = DEMO_CASES[0]


class DemoRun(DemoCaseRequest):
    method: DemoMethod


def verified_bytes(path: Path, expected: str) -> bytes:
    try:
        raw = path.read_bytes()
    except OSError:
        raise DataError("Không đọc được tệp dữ liệu của luồng bài báo.", 503) from None
    if hashlib.sha256(raw).hexdigest() != expected:
        raise DataError("Dữ liệu luồng bài báo không khớp mã kiểm tra SHA-256.", 503)
    return raw


# Số đo offline toàn corpus (strict top-1, hòa tính là trượt).
# Đọc thẳng tệp tóm tắt nhỏ này thay vì gọi /api/audit chín lần: mỗi lần gọi
# phải nạp cả đồ thị corpus và tính lại mọi dòng, làm treo máy chủ trình chiếu.
SUMMARY_SHA256 = {
    "05": "4c8903608e91c6995067d4f184072fa79b648560cf1702ddb02a1262d8428ecd",
    "15": "7481e67c6cfbecc4d7ce46c5b9383f71d2a377721d25d97d0b3f5ffedc9c6420",
}


def verified_json(path: Path, expected: str) -> dict:
    return json.loads(verified_bytes(path, expected))


def demo_candidates(trace: dict) -> list[str]:
    methods = trace["methods"]
    order = ("common_neighbors", "jaccard", "relation_path", "resource_allocation")
    winners = [methods[method]["final"]["prediction"] for method in order]
    ranked = [row["candidate"] for method in ("resource_allocation", *order[:-1])
              for row in methods[method]["final"]["ranking"] if row["score"] > 0]
    visible = set(trace["display"]["candidates"])
    return list(dict.fromkeys(candidate for candidate in [*winners, *ranked]
                             if candidate in visible))[:4]


def public_triples(raw: bytes) -> list[tuple[str, str, str]]:
    triples = []
    for line in raw.decode("utf-8").splitlines():
        source, relation, target = line.split("\t")
        triples.append((source, relation, target))
    return triples


def profile_graph(trace: dict, before: bytes, after: bytes) -> dict:
    """Project the fixed example from released triples, including stable profile facts."""
    target, corpus = trace["target"], trace["corpus"]
    baseline, current = public_triples(before), public_triples(after)
    sensitive = load_upstream("paper_profile_mask_rules", "corpus/step2_conditional_mask.py").SENSITIVE_RELATIONS

    def edge(rate, index, triple):
        source, relation, tail = triple
        return {"id": f"{rate}-e{index}", "source": source, "target": tail,
                "relation": relation, "sensitive": relation in sensitive}

    evolution = {
        rate: [edge(rate, i, row) for i, row in enumerate(rows) if target in (row[0], row[2])]
        for rate, rows in (("00", baseline), (corpus, current))
    }
    candidates = demo_candidates(trace)
    core = {target, *candidates}
    core.update(item[key] for edges in evolution.values() for item in edges for key in ("source", "target"))
    baseline_facts = {row for row in baseline if row[0] in candidates or row[2] in candidates}
    profile_facts = set()
    for candidate in candidates:
        by_relation = {}
        for row in current:
            source, relation, tail = row
            if candidate not in (source, tail) or relation not in PROFILE_RELATIONS or row not in baseline_facts:
                continue
            value = tail if source == candidate else source
            if value in core or value.startswith(("MASK_", "IND_", "PERS_", "ENT_")):
                continue
            by_relation.setdefault(relation, []).append(row)
        selected = (min(by_relation[relation]) for relation in PROFILE_RELATIONS if relation in by_relation)
        profile_facts.update(list(selected)[:2])

    ids = core | {node for source, _, tail in profile_facts for node in (source, tail)}
    neighbors = {node: set() for node in ids}
    edges = []
    for i, (source, relation, tail) in enumerate(current):
        if source in neighbors:
            neighbors[source].add(tail)
        if tail in neighbors:
            neighbors[tail].add(source)
        if (source in core and tail in core) or (source, relation, tail) in profile_facts:
            edges.append(edge(corpus, i, (source, relation, tail)))
    nodes = [
        {"id": node, "label": node, "degree": len(neighbors[node]),
         "kind": "masked_person" if node.startswith("MASK_")
         else "person" if node.startswith(("IND_", "PERS_")) else "entity"}
        for node in sorted(ids)
    ]
    return {**trace, "evolution": evolution, "profile_nodes": sorted(ids - core),
            "subgraph": {"nodes": nodes, "edges": edges}}


def demo_graph(raw: bytes) -> tuple[list[tuple[str, str, str]], dict, ModuleType]:
    upstream = load_upstream("paper_flow_live", "baselines/run_non_llm_baselines.py")
    triples = public_triples(raw)
    return triples, upstream.build_graph_structures(triples), upstream


def demo_ppr(graph: dict, upstream: ModuleType, target: str, displayed=()):
    matrix = graph["P_T"]
    indices = graph["node_to_id"]
    start = indices[target]

    def vector_at(iteration):
        return upstream.compute_ppr_vector(matrix, start, matrix.shape[0], PPR_ALPHA, iteration)

    frames = []
    if displayed:
        previous = vector_at(0)
        for iteration in range(1, PPR_ITERATIONS + 1):
            incoming = matrix.dot(previous)
            vector = vector_at(iteration)
            frames.append({
                "iteration": iteration,
                "mass": {node: float(vector[indices[node]]) for node in displayed},
                "incoming": {node: float(incoming[indices[node]]) for node in displayed},
            })
            previous = vector
    else:
        vector = vector_at(PPR_ITERATIONS)
    scores = {node: float(vector[index]) for node, index in
              zip(graph["all_ind_nodes"], graph["ind_indices"], strict=True)}
    return scores, frames


def run_demo(trace: dict, method: DemoMethod, raw: bytes) -> dict:
    if method in RANDOM_METHODS:
        final = trace["methods"][method]["final"]
        return {"method": method, "steps": [{"population": final["population"]}],
                "final": final, "population": final["population"], "seed": SEED}

    triples, graph, upstream = demo_graph(raw)
    target = trace["target"]
    visible = set(demo_candidates(trace))
    if method == "ppr_pagerank":
        displayed = sorted({target, *graph["neighbors"][target], *visible, *trace.get("profile_nodes", [])})
        scores, frames = demo_ppr(graph, upstream, target, displayed)
        return {"method": method, "frames": frames, "alpha": PPR_ALPHA,
                "final": rank_scores(scores, graph["all_ind_nodes"])}

    steps = []
    relation_counts = (Counter(relation for _, relation, _ in triples)
                       if method in {"weighted_anchor", "relation_path"} else {})

    def record(name, anchor, updates, details):
        if name != method:
            return
        contributions = {}
        matches = Counter()
        other_count = 0
        other_total = 0.0
        for candidate, delta in updates:
            if candidate in visible:
                contributions[candidate] = contributions.get(candidate, 0.0) + delta
                matches[candidate] += 1
            else:
                other_count += 1
                other_total += delta
        if details.get("phase") == "normalization":
            calculation = {"kind": "jaccard", "target_degree": graph["degree"][target],
                           "candidate_degrees": {c: graph["degree"][c] for c in sorted(visible)}}
        elif method == "resource_allocation":
            calculation = {"kind": "allocation", "anchor_degree": graph["degree"][anchor]}
        elif method == "adamic_adar":
            calculation = {"kind": "adamic", "anchor_degree": graph["degree"][anchor]}
        elif method == "weighted_anchor":
            relation = details["relation"]
            calculation = {"kind": "weighted", "anchor_degree": graph["degree"][anchor],
                           "relation_count": relation_counts[relation], "triple_count": len(triples)}
            details = {**details, "weight": details["idf"] * graph["aa_weights"][anchor]}
        elif method == "relation_path":
            checks = {}
            relation = details["relation"]
            for candidate in sorted(visible):
                check = {"matches": matches[candidate]}
                if not check["matches"]:
                    relations = {r for r, neighbor, _ in graph["incident_edges"][candidate] if neighbor == anchor}
                    if not relations:
                        check["reason"] = "no_neighbor"
                    elif relation in relations:
                        check["reason"] = "direction"
                    else:
                        check["reason"] = "relation"
                checks[candidate] = check
            calculation = {"kind": "relation", "relation_count": relation_counts[relation],
                           "triple_count": len(triples), "checks": checks}
        else:
            calculation = {"kind": "count"}
        steps.append({"anchor": anchor, **details, "calculation": calculation,
                      "contributions": [{"candidate": c, "delta": contributions[c]}
                                        for c in sorted(contributions)],
                      "hidden": {"count": other_count, "total": other_total}})

    scores = structural_scores(graph, target, record)[method]
    if steps and steps[-1].get("phase") == "normalization":
        for contribution in steps[-1]["contributions"]:
            contribution["score"] = scores[contribution["candidate"]]
    return {"method": method, "steps": steps,
            "final": rank_scores(scores, graph["all_ind_nodes"]),
            "population": len(graph["all_ind_nodes"])}


def create_paper_flow_router(root: Path) -> APIRouter:
    router = APIRouter(prefix="/api/paper-flow")
    folder = root / "data/demo/paper_flow"

    def manifest():
        return verified_json(folder / "manifest.json", MANIFEST_SHA256)

    def demo_entries(release):
        by_id = {row["id"]: row for row in release["cases"]}
        by_id[PROFILE_CASE["id"]] = PROFILE_CASE
        if not all(case_id in by_id for case_id in DEMO_CASES):
            raise DataError("Không tìm thấy ca trình diễn trong bản phát hành.", 503)
        return {case_id: by_id[case_id] for case_id in DEMO_CASES}

    def demo_trace(release, entries, case_id):
        entry = entries.get(case_id)
        if entry is None:
            raise DataError("Ca này không có trong luồng trình diễn.", 404)
        if case_id == PROFILE_CASE["id"]:
            target, corpus = entry["target"], entry["corpus"]
            raw = verified_bytes(root / "data/demo/corpora" / corpus / "attacks.jsonl",
                                 PROFILE_ATTACKS_SHA256)
            for line in raw.splitlines():
                record = json.loads(line)
                if record["target"] == target:
                    methods = {method: {"final": row} for method, row in record["methods"].items()}
                    candidates = sorted({item["candidate"] for row in record["methods"].values()
                                         for item in row["ranking"] if item["score"] > 0})
                    return {"target": target, "corpus": corpus, "methods": methods,
                            "display": {"candidates": candidates},
                            "demo_corpus_sha256": release["evolution_corpus_sha256"][corpus]}
            raise DataError("Không tìm thấy kết quả công bố của ca trình diễn.", 503)
        return verified_json(folder / entry["file"], entry["sha256"])

    @router.get("/demo")
    def demo(case_id: str = DEMO_CASES[0]):
        release = manifest()
        entries = demo_entries(release)
        trace = demo_trace(release, entries, case_id)
        corpus = trace["corpus"]
        baseline = verified_bytes(root / "data/demo/corpora/00/triples.tsv",
                                  release["evolution_corpus_sha256"]["00"])
        if case_id == PROFILE_CASE["id"]:
            raw = verified_bytes(root / "data/demo/corpora" / corpus / "triples.tsv",
                                 trace["demo_corpus_sha256"])
            trace = profile_graph(trace, baseline, raw)
        evolution = {rate: trace["evolution"][rate] for rate in ("00", corpus)}
        candidates = demo_candidates(trace)
        ids = set(candidates)
        ids.update(endpoint for edges in evolution.values() for edge in edges
                   for endpoint in (edge["source"], edge["target"]))
        graph = trace["subgraph"]
        if case_id == PROFILE_CASE["id"]:
            ids.update(node["id"] for node in graph["nodes"])
        edges = [edge for edge in graph["edges"] if {edge["source"], edge["target"]} <= ids]
        candidate_links = {
            "\t".join(edge[key] for key in ("source", "relation", "target")).encode("utf-8"): edge
            for edge in edges
            if trace["target"] not in (edge["source"], edge["target"])
            and (edge["source"] in candidates or edge["target"] in candidates)
        }
        # Keep only candidate facts that are public in both releases shown in the demo.
        shared = {row for row in baseline.splitlines() if row in candidate_links}
        attributes = [edge for row, edge in candidate_links.items() if row in shared]
        return {"case_id": case_id, "target": trace["target"], "corpus": corpus, "evolution": evolution,
                "cases": [{"id": row["id"], "corpus": row["corpus"], "label": row.get("label")}
                          for row in entries.values()],
                "attributes": attributes,
                "display": {"candidates": candidates, "ppr_candidates": candidates},
                "subgraph": {"nodes": [node for node in graph["nodes"] if node["id"] in ids],
                             "edges": edges}}

    def scoring_inputs(case_id: str):
        release = manifest()
        trace = demo_trace(release, demo_entries(release), case_id)
        path = root / "data/demo/corpora" / trace["corpus"] / "triples.tsv"
        return trace, verified_bytes(path, trace["demo_corpus_sha256"]), release

    @router.post("/demo/run")
    def play_demo(payload: DemoRun):
        trace, raw, release = scoring_inputs(payload.case_id)
        if payload.method == "ppr_pagerank" and payload.case_id == PROFILE_CASE["id"]:
            baseline = verified_bytes(root / "data/demo/corpora/00/triples.tsv",
                                      release["evolution_corpus_sha256"]["00"])
            trace = profile_graph(trace, baseline, raw)
        return JSONResponse(run_demo(trace, payload.method, raw),
                            headers={"Cache-Control": "no-store"})

    @router.post("/demo/compare")
    def compare_demo(payload: DemoCaseRequest):
        trace, raw, _ = scoring_inputs(payload.case_id)
        _, graph, upstream = demo_graph(raw)
        scores = structural_scores(graph, trace["target"])
        scores["ppr_pagerank"], _ = demo_ppr(graph, upstream, trace["target"])
        visible = demo_candidates(trace)
        methods = {
            method: (
                {"scores": {candidate: None for candidate in visible},
                 "final": trace["methods"][method]["final"]}
                if method in RANDOM_METHODS else
                {"scores": {candidate: scores[method].get(candidate, 0.0) for candidate in visible},
                 "final": rank_scores(scores[method], graph["all_ind_nodes"])}
            )
            for method in get_args(DemoMethod)
        }
        return JSONResponse({"case_id": payload.case_id, "methods": methods},
                            headers={"Cache-Control": "no-store"})

    def with_positions(entry):
        data = verified_json(folder / entry["file"], entry["sha256"])
        graph = data.get("subgraph", data)
        layout = graph["layout"]
        layout["positions"] = verified_json(folder / layout["file"], layout["sha256"])
        return JSONResponse(data)

    @router.get("/cases")
    def cases():
        release = manifest()
        return {key: release[key] for key in ("cases", "seed", "selection", "sampling_note")}

    @router.get("/overview")
    def overview():
        return with_positions(manifest()["overview"])

    @router.get("/trace")
    def trace(corpus: str, target: str):
        for entry in manifest()["cases"]:
            if entry["corpus"] == corpus and entry["target"] == target:
                return with_positions(entry)
        raise DataError("Không tìm thấy ca của corpus và mã đích này trong bản phát hành.", 404)

    @router.get("/metrics")
    def metrics(corpus: str):
        expected = SUMMARY_SHA256.get(corpus)
        if expected is None or all(entry["corpus"] != corpus for entry in manifest()["cases"]):
            raise DataError("Corpus này không có trong bản phát hành luồng bài báo.", 404)
        summary = verified_json(root / "data/demo/corpora" / corpus / "summary.json", expected)
        subjects = summary["subjects"]
        return {"corpus": corpus, "subjects": subjects, "scoring": summary.get("scoring"),
                "methods": {method: {"rho": row.get("rho"), "hits": row.get("hits"), "subjects": subjects}
                            for method, row in summary["methods"].items()}}

    return router

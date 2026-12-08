"""Offline aggregate evaluation of fictional two-key Minh Hòa releases."""
from __future__ import annotations

from collections import Counter, defaultdict
from hashlib import sha256
import json
import math
from statistics import NormalDist

from company_rag.two_key_dataset import STANDARD, build_base, destination_for, read_dataset
from company_rag.two_key_validation import validate_dataset
from company_rag.v3_dataset import ROOT, json_bytes

from .experiment import write_json
from .scoring import METHODS, build_structures, paper, predict_subject
from .two_key_policy import rule_witnesses


REPORTS = ROOT / "reports/v3"
PRIVATE = ROOT / "data/private/risk_v3_2/m2"
EXPOSURES = ("low", "mid", "high")
UPPER_BOUND = "cận trên — giả định kẻ tấn công khớp mọi hồ sơ công khai đúng người"
RANDOM = {"random_global", "random_2hop"}


def wilson(hits, subjects, level=0.95):
    if not subjects:
        return None
    z = NormalDist().inv_cdf((1 + level) / 2)
    p = hits / subjects
    center = p + z * z / (2 * subjects)
    half = z * math.sqrt((p * (1 - p) + z * z / (4 * subjects)) / subjects)
    scale = 1 + z * z / subjects
    return [max(0.0, (center - half) / scale), min(1.0, (center + half) / scale)]


def margin_curve(rows, total):
    """At each tie boundary, report precision of the answered records retained."""
    eligible = sorted(((row["margin"], row["hit"]) for row in rows
                       if row["answered"] and row["margin"] is not None), key=lambda item: item[0], reverse=True)
    curve, cumulative = [], 0
    for index, (margin, hit) in enumerate(eligible, 1):
        cumulative += hit
        if index == len(eligible) or eligible[index][0] != margin:
            curve.append({"accepted": index, "hits": cumulative, "coverage": index / total,
                          "precision": cumulative / index})
    marks = {}
    for pct in (1, 5, 10):
        count = round(total * pct / 100)
        hit_count = sum(hit for _, hit in eligible[:count])
        marks[f"{pct}%"] = {"accepted": count, "precision": hit_count / count} if 0 < count <= len(eligible) else None
    return {"points": curve, "marks": marks}


def score_graph(graph, identities, seed, corpus):
    """Predict with the paper formulas, then score in the trusted evaluator."""
    candidates = sorted(node["id"] for node in graph["nodes"]
                        if node["type"] == "employee" and node["key_role"] == "identified")
    masked = sorted(node["id"] for node in graph["nodes"]
                    if node["type"] == "employee" and node["key_role"] == "masked")
    structures = build_structures({"entities": graph["nodes"], "triples": graph["triples"],
                                   "candidates": {"employee": candidates}})["employee"]
    truth = {row["masked_key"]: row["identified_key"] for row in identities}
    if set(truth) != set(masked) or not set(truth.values()) <= set(candidates):
        raise ValueError("Danh mục đối tượng đánh giá hai khóa không khớp đồ thị.")
    reciprocal = [0.0]
    for index in range(1, len(candidates) + 1):
        reciprocal.append(reciprocal[-1] + 1 / index)
    rows = {}
    for target in masked:
        predictions, scores = predict_subject(structures, target, "employee", seed, corpus)
        actual = truth[target]
        method_rows = {}
        for method in METHODS:
            result = predictions[method]
            if method in RANDOM:
                count = result["population"]
                in_pool = method == "random_global" or actual in scores["common_neighbors"]
                mrr = reciprocal[count] / count if count and in_pool else 0.0
            else:
                mrr = paper().evaluate_ranking(scores[method], actual, candidates)["mrr"]
            method_rows[method] = {"hit": result["prediction"] == actual,
                                   "answered": result["prediction"] is not None,
                                   "margin": result["score_margin"], "mrr": mrr}
        rows[target] = method_rows
    return rows, len(candidates)


def summarize_methods(rows, sensitive_counts, confidence=0.95, *, curves=True):
    n = len(rows)
    methods = {}
    for method in METHODS:
        per_subject = [row[method] for row in rows.values()]
        hits = sum(row["hit"] for row in per_subject)
        answered = sum(row["answered"] for row in per_subject)
        methods[method] = {"hits": hits, "answered": answered, "rho": hits / n if n else None,
                           "wilson_95": wilson(hits, n, confidence), "coverage": answered / n if n else None,
                           "precision": hits / answered if answered else None,
                           "mrr": math.fsum(row["mrr"] for row in per_subject) / n if n else None,
                           "sensitive_facts_disclosed": sum(sensitive_counts[key] for key, row in rows.items()
                                                            if row[method]["hit"])}
        if curves:
            methods[method]["precision_coverage"] = (margin_curve(per_subject, n) if method not in RANDOM
                                                     else None)
    return methods


def public_merge(graph, public, identities, public_identities, aliases):
    """Trusted oracle merge; outsider profiles remain graph nodes, outside the candidate pool."""
    by_employee = {row["employee_id"]: row["identified_key"] for row in identities}
    public_people = {node["id"] for node in public["nodes"] if node["type"] == "public_person"}
    mapping = {row["pub_id"]: by_employee[row["employee_id"]] for row in public_identities
               if row["pub_id"] in public_people and row["employee_id"] in by_employee}
    channels = {alias["profile_id"]: alias["channel"] for alias in aliases if alias["alias_type"] == "profile_name"
                and alias["profile_id"] in public_people}
    nodes = {node["id"]: node for node in graph["nodes"]}
    for node in public["nodes"]:
        node_id = node["id"]
        if node_id not in mapping:
            if node_id in nodes and node["type"] != nodes[node_id]["type"]:
                raise ValueError("Kiểu node chung giữa bản phát hành và KG công khai không khớp.")
            nodes.setdefault(node_id, node)
    triples = set(map(tuple, graph["triples"]))
    sources = defaultdict(lambda: defaultdict(set))
    for h, relation, t in public["triples"]:
        head, tail = mapping.get(h, h), mapping.get(t, t)
        triples.add((head, relation, tail))
        if h in mapping:
            sources[head][tail].add(channels[h])
        if t in mapping:
            sources[tail][head].add(channels[t])
    return {"nodes": list(nodes.values()), "triples": sorted(triples)}, mapping, sources


def channel_counts(witnesses, sources, release_violators):
    contributed, new = defaultdict(set), defaultdict(set)
    for row in witnesses:
        target = row["masked_key"]
        for witness in row["common_neighbors"]:
            for channel in sources[row["identified_key"]][witness["node"]]:
                contributed[channel].add(target)
                if target not in release_violators:
                    new[channel].add(target)
    return {"all_violations_by_channel": {name: len(keys) for name, keys in sorted(contributed.items())},
            "new_violations_by_channel": {name: len(keys) for name, keys in sorted(new.items())}}


def grid(seed, variant=STANDARD, *, run_upper=False, progress=None):
    folder = destination_for(seed, variant)
    validation = validate_dataset(folder, reproduce=False)["data_profile"]
    manifest, files = read_dataset(folder)
    data = {name: json.loads(value) for name, value in files.items()}
    plan = data["plan.json"]
    if set(plan["evaluation"]["methods"]) != set(METHODS) or len(plan["evaluation"]["methods"]) != len(METHODS):
        raise ValueError("Danh sách phương pháp hai khóa khác bộ phương pháp của bài báo.")
    ids = data["evaluation/identities.json"]
    base = build_base(data["source.json"], plan, seed)
    counts = Counter(h for h, relation, _ in base.triples if relation in plan["release"]["sensitive_relations"])
    n = len(ids)
    confidence = plan["evaluation"]["confidence_level"]
    public_results, private_results, upper, upper_private = {}, {}, {}, {}
    maps = {}
    for corpus in manifest["corpora"]:
        if progress:
            progress(corpus, "none")
        graph = data[f"release/{corpus}.json"]
        events = data[f"evaluation/move_events/{corpus}.json"]
        witnesses = data[f"evaluation/rule_violations/{corpus}.json"]
        original_violators = {row["masked_key"] for row in witnesses}
        outcomes, candidates = score_graph(graph, ids, seed, corpus)
        info = validation["corpora"][corpus]
        public_results[corpus] = {"subjects": n, "candidates": candidates,
                                  "violations": len(witnesses), "violation_rate": len(witnesses) / n,
                                  "methods": summarize_methods(outcomes, counts, confidence),
                                  "utility": info["utility"], "gate": info["gate"], "move": info["move"],
                                  "artifact_sha256": manifest["files"][f"release/{corpus}.json"]["sha256"]}
        private_results[corpus] = outcomes
        if not run_upper:
            continue
        upper[corpus], upper_private[corpus] = {}, {}
        for exposure in EXPOSURES:
            if progress:
                progress(corpus, exposure)
            merged, mapping, sources = public_merge(graph, data[f"public_web/{exposure}.json"], ids,
                                                     data["evaluation/public_identity.json"],
                                                     data["public_web/entity_aliases.json"])
            maps[exposure] = mapping
            findings = rule_witnesses(merged, ids, events)
            scores, n_candidates = score_graph(merged, ids, seed, corpus)
            upper_private[corpus][exposure] = findings
            upper[corpus][exposure] = {"subjects": n, "candidates": n_candidates, "violations": len(findings),
                                       "violation_rate": len(findings) / n, "matched_profiles": len(mapping),
                                       "new_violations": sum(row["masked_key"] not in original_violators for row in findings),
                                       **channel_counts(findings, sources, original_violators),
                                       "methods": summarize_methods(scores, counts, confidence)}
    provenance = {"seed": seed, "variant": variant, "plan_sha256": manifest["plan_sha256"],
                  "manifest_sha256": sha256(json_bytes(manifest)).hexdigest(), "method_order": METHODS,
                  "structural_mrr": "reciprocal_midrank_as_in_paper", "random_mrr": "expected_random_rank_within_pool",
                  "llm": {"status": "pending"}}
    suffix = f"{seed}" if variant == STANDARD else f"{seed}_{variant}"
    write_json(REPORTS / f"two_key_grid_{suffix}.json", {**provenance, "corpora": public_results})
    write_json(PRIVATE / suffix / "outcomes.json", {**provenance, "corpora": private_results})
    if run_upper:
        write_json(REPORTS / f"two_key_public_upper_{suffix}.json",
                   {**provenance, "label": UPPER_BOUND, "corpora": upper})
        write_json(PRIVATE / suffix / "public_upper_details.json",
                   {**provenance, "label": UPPER_BOUND, "merge_keys": maps, "witnesses": upper_private})
    return {"seed": seed, "variant": variant, "main_cells": len(public_results),
            "public_upper_cells": sum(map(len, upper.values()))}

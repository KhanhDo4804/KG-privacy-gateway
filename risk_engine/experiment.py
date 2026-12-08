"""Run the seeded grid, with private labels used only for offline evaluation."""
from __future__ import annotations

from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
from tempfile import NamedTemporaryFile

from company_rag.v3_dataset import (
    DEFAULT_OUTPUT, EXPOSURE_LEVELS, RELEASE_LEVELS, ROOT, json_bytes, legacy_data_path, legacy_report_path, load_dataset,
)
from company_rag.v3_graphs import identity_rows
from .scoring import METHODS, build_structures, predict_subject
from .utility import utility
from .v3 import AssessmentGraph, rank


REPORTS = legacy_report_path(ROOT)
CACHE_ROOT = legacy_data_path(ROOT, "public", "company_v3_1")
RULES_ROOT = legacy_data_path(ROOT, "private", "risk_v3_1") / "rules"
V3_METHODS = (*METHODS, "qi_match", "khop_path")
CACHE_VERSION = 3


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, prefix=".pending-", delete=False) as stream:
        temporary = Path(stream.name)
        stream.write(json_bytes(data))
    try:
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def truths(graph: AssessmentGraph, release_ids: list[dict], public_ids: list[dict]) -> dict[str, set[str]]:
    identity_nodes = defaultdict(set)
    for entry in public_ids:
        if entry["employee_id"] is not None and entry["pub_id"] in graph.candidate_set:
            identity_nodes[entry["employee_id"]].add(entry["pub_id"])
    result = {}
    for row in release_ids:
        result[row["masked_key"]] = set(identity_nodes[row["employee_id"]])
    return result


def _reciprocal_rank(scores, gold, prediction):
    if scores is None:
        return float(prediction in gold)
    best = max((scores.get(candidate, 0.0) for candidate in gold), default=0.0)
    if best <= 0:
        return 0.0
    better = sum(score > best for score in scores.values())
    tied = sum(score == best for score in scores.values())
    return 1 / (1 + better + (tied - 1) / 2)


def _size_bucket(size):
    if size < 2:
        return str(size)
    if size <= 5:
        return "2-5"
    if size <= 20:
        return "6-20"
    return ">20"


def _rule_counts(distances, k, total):
    result = {}
    for category in ("strict", "informative"):
        count = sum(0 < edges <= k + 1 for edges in distances[category])
        result[category] = {"count": count, "fraction": count / total, "percent": 100 * count / total}
    return result


def assess(release: dict, public: dict, *, seed: int, level: str, exposure: str, ks: tuple[int, ...],
           policy: dict, release_ids: list[dict], public_ids: list[dict], utility_result: dict) -> tuple[list[dict], list[dict]]:
    sensitive = {relation for relation, label in policy["relation_labels"].items() if label == "sensitive"}
    graph = AssessmentGraph(release, public, policy["hub_fraction"], sensitive)
    gold_keys = truths(graph, release_ids, public_ids)
    structures = build_structures(graph.paper_input())["person"] if graph.candidates else None
    counts = {k: {method: Counter() for method in V3_METHODS} for k in ks}
    anonymous = Counter()
    possible_values = defaultdict(set)
    real_values = defaultdict(set)
    distances = defaultdict(list)
    rows = []
    max_k = max(ks)
    for target in graph.subjects:
        gold = gold_keys[target]
        for category in ("strict", "informative"):
            path = graph.shortest(target, gold, max_k, informative=category == "informative") if gold else []
            distances[category].append(len(path) - 1)
        if structures is not None:
            methods, scores = predict_subject(structures, target, "person", seed, f"{level}:{exposure}")
        else:
            methods = {method: rank({}, []) for method in METHODS}
            scores = {}
        qi_scores = graph.qi_scores(target)
        methods["qi_match"] = rank(qi_scores, graph.candidates, unique_set=True)
        scores["qi_match"] = qi_scores
        anonymous[_size_bucket(len(qi_scores))] += 1
        properties = graph.sensitive[target]
        for candidate in qi_scores:
            for relation, values in properties.items():
                possible_values[candidate, relation].update(values)
                if candidate in gold:
                    real_values[candidate, relation].update(values)
        path_scores = graph.khop_scores(target, max_k) if graph.candidates else [{} for _ in range(max_k + 1)]
        path_results = {str(k): rank(path_scores[k], graph.candidates) for k in ks}
        rows.append({"target": target, "anonymity_size": len(qi_scores), "methods": methods, "khop": path_results})
        item_count = sum(map(len, properties.values()))
        for method, prediction in methods.items():
            guess = prediction["prediction"]
            hit = guess is not None and guess in gold
            rr = _reciprocal_rank(scores.get(method), gold, guess)
            for k in ks:
                item = counts[k][method]
                item["answered"] += int(guess is not None)
                item["hits"] += int(hit)
                item["mrr_sum"] += rr
                item["attributes"] += item_count if hit else 0
        for k in ks:
            guess = path_results[str(k)]["prediction"]
            hit = guess is not None and guess in gold
            item = counts[k]["khop_path"]
            item["answered"] += int(guess is not None)
            item["hits"] += int(hit)
            item["mrr_sum"] += _reciprocal_rank(path_scores[k], gold, guess)
            item["attributes"] += item_count if hit else 0
    total = len(graph.subjects)
    inferred = {key: values for key, values in possible_values.items() if len(values) == 1}
    confirmed = {key: values for key, values in inferred.items() if values == real_values.get(key)}
    metrics = []
    for k in ks:
        method_metrics = {}
        for method, item in counts[k].items():
            hits, answered = item["hits"], item["answered"]
            method_metrics[method] = {"hits": hits, "answered": answered, "rho": hits / total,
                                      "coverage": answered / total, "precision": hits / answered if answered else None,
                                      "mrr": item["mrr_sum"] / total}
        metrics.append({"level": level, "exposure": exposure, "k": k, "subjects": total, "candidates": len(graph.candidates),
                        "hub_limit": graph.hub_limit, "violations": _rule_counts(distances, k, total),
                        "anonymity": {key: anonymous[key] for key in ("0", "1", "2-5", "6-20", ">20")},
                        "methods": method_metrics,
                        "sensitive_exposure": {
                            "by_linkage": {method: {"subjects": item["hits"], "attributes": item["attributes"]}
                                           for method, item in counts[k].items()},
                            "homogeneity": {"inferred_identity_attributes": len(inferred),
                                            "confirmed_identity_attributes": len(confirmed)},
                        }, "utility": utility_result})
    return metrics, rows


def input_hash(*values) -> str:
    return sha256(json_bytes([CACHE_VERSION, *values])).hexdigest()


def report_rules(data: dict, seed: int, level: str, exposure: str, k: int) -> dict:
    graph = AssessmentGraph(data[f"release/{level}.json"], data[f"public_web/{exposure}.json"],
                            data["policy/policy.json"]["hub_fraction"])
    true_ids = truths(graph, identity_rows(data["source.json"], seed), data["evaluation/public_identity.json"])
    label_errors = {row["relation"] for row in data["evaluation/label_errors.json"] if row["corpus"] == level}
    levels = EXPOSURE_LEVELS[:EXPOSURE_LEVELS.index(exposure) + 1]
    channels = {row["entity_id"]: row["channel"] for row in data["public_web/entity_aliases.json"]
                if row["alias_type"] == "profile_name" and row["first_exposure"] in levels}
    examples_count = data["policy/policy.json"]["path_examples"]
    rows, lengths = [], defaultdict(list)
    sensitive_first = 0
    for target in graph.subjects:
        destinations = true_ids[target]
        strict = graph.shortest(target, destinations, k) if destinations else []
        helpful = graph.shortest(target, destinations, k, informative=True) if strict else []
        lengths["strict"].append(len(strict) - 1)
        lengths["informative"].append(len(helpful) - 1)
        if not strict:
            continue
        sensitive_steps = {value for values in graph.sensitive[target].values() for value in values}
        if sensitive_steps and graph.shortest(target, destinations, k, first_steps=sensitive_steps):
            sensitive_first += 1
        paths = [strict] + [path for path in graph.examples(target, destinations, k, examples_count) if path != strict]
        if helpful and helpful not in paths:
            paths.insert(1, helpful)
        evidence = []
        for path in paths[:examples_count]:
            first = graph.evidence[path[0], path[1]]
            evidence.append({"nodes": path, "first_relations": sorted({rel for _, rel, _ in first}),
                             "first_origin": "label_error" if any(edge[1] in label_errors for edge in first) else "release",
                             "publication_channel": channels.get(path[-1]),
                             "weak": any(node in graph.hubs for node in path[1:-1])})
        rows.append({"target": target, "strict": True, "informative": bool(helpful),
                     "shortest": strict, "examples": evidence})
    return {"seed": seed, "level": level, "exposure": exposure, "k": k, "subjects": len(graph.subjects),
            "violations": _rule_counts(lengths, k, len(graph.subjects)), "sensitive_first_subjects": sensitive_first,
            "records": rows}


def run_grid(seed: int, *, folder: Path | None = None, progress=None) -> dict:
    source_folder = folder or DEFAULT_OUTPUT / str(seed)
    manifest, data = load_dataset(source_folder)
    if manifest["seed"] != seed:
        raise ValueError("Seed không khớp manifest.")
    cache = CACHE_ROOT / str(seed)
    policy, plan = data["policy/policy.json"], data["plan.json"]
    ks = tuple(plan["evaluation"]["grid_k"])
    source, identities = data["source.json"], identity_rows(data["source.json"], seed)
    public_ids = data["evaluation/public_identity.json"]
    # Include the entire bound dataset and policy in the cache key, because aggregate
    # evaluation additionally depends on the offline answer keys and source utility.
    dataset_hash = sha256(json_bytes(manifest)).hexdigest()
    reports = []
    for name in [*(f"release/{level}.json" for level in RELEASE_LEVELS), *(f"public_web/{e}.json" for e in EXPOSURE_LEVELS)]:
        write_json(cache / name, data[name])
    write_json(cache / "policy.json", policy)
    for level in RELEASE_LEVELS:
        release = data[f"release/{level}.json"]
        usefulness = utility(release, source, identities, plan)
        for exposure in EXPOSURE_LEVELS:
            digest = input_hash(dataset_hash, level, exposure, ks)
            path = cache / "cells" / f"{level}-{exposure}.json"
            saved = json.loads(path.read_bytes()) if path.is_file() else {}
            if saved.get("input_sha256") == digest:
                metrics = saved["metrics"]
            else:
                metrics, rows = assess(release, data[f"public_web/{exposure}.json"], seed=seed, level=level, exposure=exposure,
                                       ks=ks, policy=policy, release_ids=identities, public_ids=public_ids,
                                       utility_result=usefulness)
                write_json(path, {"input_sha256": digest, "metrics": metrics, "predictions": rows})
            reports.extend(metrics)
            if progress is not None:
                progress(level, exposure)
    report = {"seed": seed, "input_sha256": dataset_hash, "plan_sha256": manifest["plan_sha256"],
              "levels": list(RELEASE_LEVELS), "exposures": list(EXPOSURE_LEVELS), "k": list(ks), "cells": reports}
    write_json(REPORTS / f"grid_L_{seed}.json", report)
    write_json(cache / "index.json", {"seed": seed, "input_sha256": dataset_hash, "levels": list(RELEASE_LEVELS),
                                      "exposures": list(EXPOSURE_LEVELS), "k": list(ks), "methods": list(V3_METHODS)})
    return report

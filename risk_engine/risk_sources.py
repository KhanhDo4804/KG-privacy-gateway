"""Offline R8 path attribution, contribution accounting and controlled comparisons."""
from __future__ import annotations

from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
import gzip
from hashlib import sha256
import json
import math
from pathlib import Path
from tempfile import NamedTemporaryFile

from company_rag.v3_dataset import DEFAULT_OUTPUT, RELEASE_LEVELS, ROOT, json_bytes, legacy_data_path, load_dataset
from company_rag.v3_graphs import identity_rows
from .ablation import DEFAULT_RARE_DEGREE, evaluate, interventions, measure
from .experiment import CACHE_ROOT, input_hash, truths, write_json
from .v3 import AssessmentGraph, QI_FIELDS


METHODS = ("resource_allocation", "adamic_adar", "jaccard", "khop_path", "qi_match")
PRIVATE_SOURCES = legacy_data_path(ROOT, "private", "risk_v3_1") / "sources"
ANALYSIS_VERSION = 1
CHANNEL_GUIDANCE = {
    "company_team": "Rà soát thông tin nhân sự xuất hiện trên trang đội ngũ.",
    "professional": "Hướng dẫn nhân viên rà soát thuộc tính trên hồ sơ nghề nghiệp.",
    "press": "Rà soát mức chi tiết về người tham gia trong bài viết giới thiệu dự án.",
    "technical": "Rà soát các hồ sơ kỹ thuật công khai có thông tin về kỹ năng hiếm hoặc dự án.",
    "social": "Hướng dẫn nhân viên rà soát tùy chọn chia sẻ quê quán và nơi sinh trên hồ sơ xã hội.",
}


def paths_to_public(graph, target, candidates):
    """Enumerate all simple paths with at most two intermediates, including longer alternatives to a hit."""
    if not candidates:
        return
    neighbors = graph.neighbors
    penultimate = set().union(*(neighbors[public] for public in candidates))
    for first in sorted(neighbors[target] - {target}):
        if first in candidates:
            yield target, first
        for candidate in sorted((neighbors[first] & candidates) - {target, first}):
            yield target, first, candidate
        for second in sorted((neighbors[first] & penultimate) - {target, first}):
            for candidate in sorted((neighbors[second] & candidates) - {target, first, second}):
                yield target, first, second, candidate


def _first_relations(graph, head, tail):
    return sorted({edge[1] for edge in graph.evidence[head, tail]})


def _aggregate_anchor(graph, node_id):
    role = graph.nodes[node_id]["key_role"]
    if role in {"masked", "identified"}:
        return f"people_{role}"
    return node_id


def _anchor_row(graph, key):
    if key == "people_masked":
        return {"label": "Hồ sơ ẩn danh trung gian", "degree": None}
    if key == "people_identified":
        return {"label": "Hồ sơ công khai trung gian", "degree": None}
    return {"label": graph.nodes[key]["label"], "degree": graph.degree[key]}


def _counts(counts, total, limit=None):
    ordered = sorted(counts, key=lambda key: (-counts[key], key))
    return [{"key": key, "subjects": counts[key], "fraction": counts[key] / total}
            for key in ordered[:limit]]


def attribute_paths(graph, gold, channels, trace=None):
    counts = {key: Counter() for key in ("attributes", "anchors", "channels")}
    strict, informative = 0, 0
    for target in graph.subjects:
        seen = {key: set() for key in counts}
        has_informative = False
        for path in paths_to_public(graph, target, gold[target]):
            attributes = _first_relations(graph, *path[:2])
            anchors = path[1:-1]
            channel = channels[path[-1]]
            seen["attributes"].update(attributes)
            seen["anchors"].update(_aggregate_anchor(graph, node) for node in anchors)
            seen["channels"].add(channel)
            has_informative |= all(node not in graph.hubs for node in anchors)
            if trace is not None:
                trace({"subject": target, "public_profile": path[-1], "channel": channel, "attributes": attributes,
                       "anchors": [{"id": node, "degree": graph.degree[node]} for node in anchors]})
        strict += bool(seen["channels"])
        informative += has_informative
        for key, counter in counts.items():
            counter.update(seen[key])
    total = len(graph.subjects)
    return {"subjects": total, "strict": strict, "informative": informative,
            "attributes": _counts(counts["attributes"], total),
            "anchors": [row | _anchor_row(graph, row["key"]) for row in _counts(counts["anchors"], total, 20)],
            "channels": _counts(counts["channels"], total)}


def _allocate(total, keys, scores):
    for key in keys:
        scores[key] += total / len(keys)


def score_parts(graph, target, candidate, method):
    """Partition each score by intermediate anchors and first-edge relations independently."""
    anchors, relations = defaultdict(float), defaultdict(float)
    if method == "qi_match":
        published = graph.qi_candidates[candidate]
        for field, values in published.items():
            matches = {(relation, anchor) for relation in QI_FIELDS[field]
                       for anchor in graph.attributes[target].get(relation, ())
                       if any(graph.qi_compatible(field, graph.qi_value(field, anchor), value) for value in values)}
            _allocate(1 / len(published), sorted({anchor for _, anchor in matches}), anchors)
            _allocate(1 / len(published), sorted({relation for relation, _ in matches}), relations)
    elif method == "khop_path":
        for path in paths_to_public(graph, target, {candidate}):
            intermediate = path[1:-1]
            if any(node in graph.hubs for node in intermediate):
                continue
            weight = math.prod(1 / graph.degree[node] for node in intermediate)
            _allocate(weight, intermediate, anchors)
            _allocate(weight, _first_relations(graph, *path[:2]), relations)
    else:
        shared = graph.neighbors[target] & graph.neighbors[candidate]
        union_size = len(graph.neighbors[target] | graph.neighbors[candidate])
        for anchor in sorted(shared):
            if method == "resource_allocation":
                weight = 1 / graph.degree[anchor]
            elif method == "adamic_adar":
                weight = 1 / math.log(max(2, graph.degree[anchor]))
            else:
                weight = 1 / union_size
            anchors[anchor] += weight
            _allocate(weight, _first_relations(graph, target, anchor), relations)
    return anchors, relations


def score_attribution(graph, gold, predictions):
    result = {method: [0, Counter(), Counter()] for method in METHODS}
    for row in predictions:
        target = row["target"]
        for method, (hits, anchors, relations) in result.items():
            candidate = (row["khop"]["2"] if method == "khop_path" else row["methods"][method])["prediction"]
            if candidate not in gold[target]:
                continue
            by_anchor, by_relation = score_parts(graph, target, candidate, method)
            for node, score in by_anchor.items():
                anchors[_aggregate_anchor(graph, node)] += score
            relations.update(by_relation)
            result[method][0] = hits + 1
    return {method: {"hits": hits, "score_sum": sum(relations.values()),
                     "attributes": [{"key": key, "score": value} for key, value in relations.most_common()],
                     "anchors": [{"key": key, "score": value} | _anchor_row(graph, key)
                                 for key, value in anchors.most_common(20)]}
            for method, (hits, anchors, relations) in result.items()}


def analysis_key(version, level, exposure):
    return input_hash("risk_sources", ANALYSIS_VERSION, version, level, exposure, 2)


def source_path(root, seed, level, exposure):
    return Path(root) / str(seed) / "sources" / f"{level}-{exposure}.json"


def read_sources(root, seed, version, level, exposure):
    try:
        summary = json.loads(source_path(root, seed, level, exposure).read_bytes())
    except (FileNotFoundError, ValueError):
        return None
    fields = ("analysis_sha256", "seed", "level", "exposure", "k", "paths", "contributions", "ablation", "governance")
    if not isinstance(summary, dict) or not set(fields) <= summary.keys() or summary["analysis_sha256"] != analysis_key(version, level, exposure):
        return None
    return {field: summary[field] for field in fields}


def _trace_paths(path, graph, gold, channels):
    path.parent.mkdir(parents=True, exist_ok=True)
    stream = NamedTemporaryFile(dir=path.parent, prefix=".paths-", delete=False)
    temporary = Path(stream.name)
    try:
        with stream, gzip.GzipFile(filename="", fileobj=stream, mode="wb", mtime=0) as archive:
            summary = attribute_paths(graph, gold, channels, lambda row: archive.write(json_bytes(row)))
        temporary.replace(path)
        return summary
    finally:
        temporary.unlink(missing_ok=True)


def _run_exposure(seed, exposure):
    manifest, data = load_dataset(DEFAULT_OUTPUT / str(seed))
    version = sha256(json_bytes(manifest)).hexdigest()
    identities = identity_rows(data["source.json"], seed)
    public = data[f"public_web/{exposure}.json"]
    public_ids = data["evaluation/public_identity.json"]
    channels = {row["profile_id"]: row["channel"] for row in data["public_web/entity_aliases.json"]
                if row["alias_type"] == "profile_name"}
    policy = data["policy/policy.json"]
    rare_degree = policy.get("rare_anchor_max_degree", DEFAULT_RARE_DEGREE)
    completed = 0
    for level in ("L3", *(level for level in RELEASE_LEVELS if level != "L3")):
        output = source_path(CACHE_ROOT, seed, level, exposure)
        digest = analysis_key(version, level, exposure)
        trace_file = PRIVATE_SOURCES / str(seed) / f"{level}-{exposure}-{digest[:12]}.jsonl.gz"
        if output.is_file() and trace_file.is_file() and json.loads(output.read_bytes())["analysis_sha256"] == digest:
            completed += 1
            continue
        saved = json.loads((CACHE_ROOT / str(seed) / "cells" / f"{level}-{exposure}.json").read_bytes())
        if saved["input_sha256"] != input_hash(version, level, exposure, data["plan.json"]["evaluation"]["grid_k"]):
            raise ValueError("Lưới rủi ro chưa khớp manifest của bộ dữ liệu.")
        baseline = next(metrics for metrics in saved["metrics"] if metrics["k"] == 2)
        release = data[f"release/{level}.json"]
        graph = AssessmentGraph(release, public, policy["hub_fraction"])
        gold = truths(graph, identities, public_ids)
        paths = _trace_paths(trace_file, graph, gold, channels)
        if any(paths[name] != baseline["violations"][name]["count"] for name in ("strict", "informative")):
            raise ValueError("Phân rã đường vi phạm không khớp kết quả kiểm toán.")
        contributions = score_attribution(graph, gold, saved["predictions"])
        options = interventions(release, level, data["evaluation/label_errors.json"])

        def evaluation(changed):
            return evaluate(changed, public, data=data, identities=identities, seed=seed, level=level, exposure=exposure)

        ablation = measure(release, public, baseline, options, evaluation, rare_degree=rare_degree)
        guidance = [{"channel": row["key"], "subjects": row["subjects"],
                     "text": CHANNEL_GUIDANCE.get(row["key"], "Rà soát các trường nhân sự được công bố qua kênh này.")}
                    for row in paths["channels"]]
        write_json(output, {"analysis_sha256": digest, "seed": seed, "level": level, "exposure": exposure,
                            "k": 2, "paths": paths, "contributions": contributions,
                            "ablation": ablation, "governance": guidance})
        completed += 1
        print(f"seed={seed} {level} {exposure}: {len(ablation)} ablation", flush=True)
    return completed


def run_sources(seeds, *, jobs):
    tasks = [(seed, exposure) for exposure in ("mid", "high", "low", "none") for seed in seeds]
    if jobs == 1:
        return sum(_run_exposure(*scope) for scope in tasks)
    with ProcessPoolExecutor(max_workers=min(jobs, len(tasks))) as pool:
        return sum(pool.map(_run_exposure, *zip(*tasks)))

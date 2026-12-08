"""Nine offline methods, using the paper's graph builder and strict evaluator."""
from __future__ import annotations

import collections
import heapq
import json
import math
import random
import time

from .common import (CORPORA, PRIVATE, SEED, corpus_path, load_upstream,
                     read_json, sha256, triples, write_json)

STRUCTURAL = ("common_neighbors", "jaccard", "adamic_adar",
              "resource_allocation", "weighted_anchor", "ppr_pagerank")
CONTROLS = ("random_global", "random_2hop", "relation_path")
METHODS = STRUCTURAL + CONTROLS


def rank_scores(scores: dict, candidates: list[str], top_k: int = 5) -> dict:
    """Include implicit zeros; ties and all-zero scores never yield a prediction."""
    if not candidates:
        raise ValueError("Empty candidate population")
    positive = {candidate: float(value) for candidate, value in scores.items() if value > 0}
    top = heapq.nsmallest(top_k, positive.items(), key=lambda item: (-item[1], item[0]))
    if len(top) < min(top_k, len(candidates)):
        for candidate in candidates:
            if candidate not in positive:
                top.append((candidate, 0.0))
                if len(top) >= min(top_k, len(candidates)):
                    break
    score1 = top[0][1]
    score2 = top[1][1] if len(top) > 1 else 0.0
    tie_count = (sum(value == score1 for value in positive.values())
                 if score1 > 0 else len(candidates))
    margin = score1 - score2
    return {
        "prediction": top[0][0] if score1 > 0 and tie_count == 1 else None,
        "ranking": [{"candidate": candidate, "score": value} for candidate, value in top],
        "score_margin": margin,
        "relative_margin": margin / score1 if score1 else 0.0,
        "top_ties": tie_count, "scored_candidates": len(positive),
    }


def structural_scores(graph: dict, target: str, record_step=None) -> dict:
    """Optionally record the same increments used by the scorer, in scoring order."""
    neighbors = graph["neighbors"].get(target, set())
    cn, aa, ra, wa, rel = [collections.defaultdict(float) for _ in range(5)]
    for anchor in sorted(neighbors):
        candidates = graph["neighbor_to_ind"].get(anchor, ())
        aa_weight = graph["aa_weights"].get(anchor, 0.0)
        ra_weight = graph["ra_weights"].get(anchor, 0.0)
        for candidate in candidates:
            cn[candidate] += 1.0
            aa[candidate] += aa_weight
            ra[candidate] += ra_weight
        if record_step is not None:
            for method, weight in (("common_neighbors", 1.0), ("jaccard", 1.0),
                                   ("adamic_adar", aa_weight), ("resource_allocation", ra_weight)):
                record_step(method, anchor, ((c, weight) for c in candidates), {"weight": weight})
    jac = {candidate: shared / (len(neighbors) + graph["degree"][candidate] - shared)
           for candidate, shared in cn.items()
           if len(neighbors) + graph["degree"][candidate] - shared > 0}
    if record_step is not None:
        record_step("jaccard", None, ((c, v - cn[c]) for c, v in jac.items()), {"phase": "normalization"})
    for relation, anchor, direction in graph["incident_edges"].get(target, []):
        idf = graph["rel_idf"].get(relation, 1.0)
        matches = graph["rel_path_index"].get((relation, anchor, direction), ())
        for candidate in matches:
            rel[candidate] += idf
        candidates = graph["neighbor_to_ind"].get(anchor, ())
        weight = idf * graph["aa_weights"].get(anchor, 0.0)
        for candidate in candidates:
            wa[candidate] += weight
        if record_step is not None:
            details = {"relation": relation, "direction": direction, "idf": idf}
            record_step("weighted_anchor", anchor, ((c, weight) for c in candidates), details)
            record_step("relation_path", anchor, ((c, idf) for c in matches), details)
    return dict(zip(("common_neighbors", "jaccard", "adamic_adar", "resource_allocation",
                     "weighted_anchor", "relation_path"), (cn, jac, aa, ra, wa, rel)))


def score_subject(graph: dict, target: str, upstream) -> dict:
    scores = structural_scores(graph, target)
    if target in graph["node_to_id"]:
        vector = upstream.compute_ppr_vector(
            graph["P_T"], graph["node_to_id"][target], graph["P_T"].shape[0], 0.85, 15)
        values = vector[graph["ind_indices"]]
        ppr = {candidate: float(values[index])
               for index, candidate in enumerate(graph["all_ind_nodes"])}
    else:
        ppr = {}
    scores["ppr_pagerank"] = ppr
    return {name: scores[name] for name in STRUCTURAL + ("relation_path",)}


def run_baselines(rates=None) -> dict:
    upstream = load_upstream("paper_baselines", "baselines/run_non_llm_baselines.py")
    all_summaries = {}
    for rate in rates or CORPORA:
        started = time.perf_counter()
        path = corpus_path(rate)
        victims = read_json(path / "victims.json")
        graph = upstream.build_graph_structures(list(triples(path / "train.txt")))
        candidates = graph["all_ind_nodes"]
        rng = random.Random(SEED)
        output = PRIVATE / "baseline_cache" / f"{rate}.jsonl"
        output.parent.mkdir(parents=True, exist_ok=True)
        pending = output.with_suffix(".jsonl.tmp")
        totals = {method: {"hits": 0, "mrr_sum": 0.0} for method in METHODS}
        with pending.open("w", encoding="utf-8", newline="\n") as handle:
            for index, (target, truth) in enumerate(victims.items(), 1):
                scores_by_method = score_subject(graph, target, upstream)
                rows = {}
                for method, scores in scores_by_method.items():
                    row = rank_scores(scores, candidates)
                    evaluation = upstream.evaluate_ranking(scores, truth, candidates)
                    row["evaluation"] = {"hit": bool(evaluation["top1"]),
                                         "mrr": evaluation["mrr"]}
                    totals[method]["hits"] += int(evaluation["top1"])
                    totals[method]["mrr_sum"] += evaluation["mrr"]
                    rows[method] = row
                # Same RNG calls and victim order as the upstream random controls.
                guess_global = candidates[rng.randrange(len(candidates))]
                pool = sorted(scores_by_method["common_neighbors"])
                guess_twohop = pool[rng.randrange(len(pool))] if pool else None
                for method, guess, population in (
                    ("random_global", guess_global, candidates),
                    ("random_2hop", guess_twohop, pool),
                ):
                    hit = guess == truth
                    probability = 1.0 / len(population) if population else 0.0
                    rows[method] = {
                        "prediction": guess, "ranking": [],
                        "score_margin": None, "relative_margin": None,
                        "population": len(population), "sampling_probability": probability,
                        "evaluation": {"hit": hit},
                    }
                    totals[method]["hits"] += int(hit)
                handle.write(json.dumps({"target": target, "methods": rows},
                                        ensure_ascii=False, allow_nan=False) + "\n")
                if index % 500 == 0 or index == len(victims):
                    print(f"{rate}: {index}/{len(victims)} subjects, "
                          f"{time.perf_counter() - started:.1f}s", flush=True)
        pending.replace(output)
        summary = {
            "corpus": rate, "seed": SEED, "subjects": len(victims),
            "corpus_sha256": sha256(path / "train.txt"),
            "cache_sha256": sha256(output),
            "candidate_count": len(candidates),
            "score_margin_definition": "top score minus second score; no truth used",
            "scoring": "strict unique positive top-1; ties are failures",
            "methods": {
                method: {"hits": values["hits"], "rho": values["hits"] / len(victims),
                         "mrr": (values["mrr_sum"] / len(victims)
                                 if method not in ("random_global", "random_2hop") else None)}
                for method, values in totals.items()
            },
        }
        write_json(PRIVATE / "baseline_cache" / f"{rate}_summary.json", summary)
        all_summaries[rate] = summary
        print(f"{rate}: nine methods cached", flush=True)
    return all_summaries

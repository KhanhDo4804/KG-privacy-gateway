"""Paper scoring formulas adapted to explicit, typed candidate registries.

Prediction functions receive only the published graph. Truth is used exclusively
by evaluate_predictions, after all predictions and margins have been computed.
"""
from __future__ import annotations

from collections import Counter, defaultdict
import copy
from functools import lru_cache
import hashlib
import math
import random

import numpy as np
import scipy.sparse as sp

from fb15k_demo.baselines import STRUCTURAL, CONTROLS, METHODS, rank_scores, score_subject
from fb15k_demo.common import load_upstream


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _control_rng(seed: int, stream: str) -> random.Random:
    # Keep the seed namespace so existing releases reproduce their control draws.
    material = f"company-x-experiments-v1:{seed}:{stream}".encode()
    return random.Random(int.from_bytes(hashlib.sha256(material).digest(), "big"))


@lru_cache(maxsize=1)
def paper():
    return load_upstream("risk_engine_paper_baselines", "baselines/run_non_llm_baselines.py")


def build_structures(public: dict) -> dict:
    registry = {row["id"]: row for row in public["entities"]}
    _require(len(registry) == len(public["entities"]), "Duplicate registry nodes")
    nodes = sorted(registry)
    node_to_id = {node: i for i, node in enumerate(nodes)}
    neighbors = {node: set() for node in nodes}
    incident = {node: [] for node in nodes}
    triples = sorted(tuple(row) for row in public["triples"])
    _require(len(triples) == len(set(triples)), "Duplicate triples in attack input")
    freq = Counter()
    for head, relation, tail in triples:
        _require(head in registry and tail in registry, "Attack input has unknown nodes")
        neighbors[head].add(tail)
        neighbors[tail].add(head)
        incident[head].append((relation, tail, "out"))
        incident[tail].append((relation, head, "in"))
        freq[relation] += 1
    degree = {node: len(adjacent) for node, adjacent in neighbors.items()}
    rows, cols, data = [], [], []
    for node in nodes:
        for neighbor in sorted(neighbors[node]):
            rows.append(node_to_id[neighbor])
            cols.append(node_to_id[node])
            data.append(1.0 / degree[node])
    transition = sp.csr_matrix((data, (rows, cols)), shape=(len(nodes), len(nodes)), dtype=np.float32)
    common = {"neighbors": neighbors, "incident_edges": incident, "degree": degree,
              "rel_idf": {rel: math.log((len(triples) + 1.0) / (count + 1.0)) for rel, count in freq.items()},
              "aa_weights": {node: 1.0 / math.log(max(2, size)) for node, size in degree.items()},
              "ra_weights": {node: 1.0 / max(1, size) for node, size in degree.items()},
              "node_to_id": node_to_id, "P_T": transition}
    structures = {}
    for kind, raw_pool in sorted(public["candidates"].items()):
        pool = sorted(raw_pool)
        _require(bool(pool) and len(pool) == len(set(pool)), "Candidate pools must be nonempty and unique")
        _require(all(node in registry and registry[node]["type"] == kind
                     and registry[node]["key_role"] == "identified" for node in pool), "Candidates cross subject types")
        by_neighbor, by_path = defaultdict(list), defaultdict(list)
        for candidate in pool:
            for anchor in sorted(neighbors[candidate]):
                by_neighbor[anchor].append(candidate)
            for rel, anchor, direction in incident[candidate]:
                by_path[rel, anchor, direction].append(candidate)
        structures[kind] = {**common, "all_ind_nodes": pool, "neighbor_to_ind": by_neighbor,
                            "rel_path_index": by_path,
                            "ind_indices": np.array([node_to_id[node] for node in pool], dtype=np.int32)}
    return structures


def predict_corpus(public: dict, seed: int, corpus_id: str) -> tuple[list[dict], dict]:
    """No source IDs, source tables, MOVE log, or answer key enters this function."""
    structures = build_structures(public)
    predictions, all_scores = [], {}
    subjects = sorted(public["subjects"], key=lambda row: (row["subject_type"], row["masked_key"]))
    _require(len(subjects) == len({row["masked_key"] for row in subjects}), "Duplicate attack subjects")
    entity_by_id = {row["id"]: row for row in public["entities"]}
    for subject in subjects:
        target, kind = subject["masked_key"], subject["subject_type"]
        _require(kind in structures and target in entity_by_id and entity_by_id[target]["type"] == kind
                 and entity_by_id[target]["key_role"] == "masked", "Invalid masked subject")
        methods, scores = predict_subject(structures[kind], target, kind, seed, corpus_id)
        predictions.append({"corpus": corpus_id, "target": target, "subject_type": kind,
                            "methods": {name: methods[name] for name in METHODS}})
        all_scores[target] = scores
    return predictions, all_scores


def predict_subject(graph: dict, target: str, kind: str, seed: int, corpus_id: str) -> tuple[dict, dict]:
    pool = graph["all_ind_nodes"]
    scores = score_subject(graph, target, paper())
    methods = {method: rank_scores(values, pool, top_k=5) for method, values in scores.items()}
    for method, population in (("random_global", pool), ("random_2hop", sorted(scores["common_neighbors"]))):
        control_random = _control_rng(seed, f"control:{corpus_id}:{kind}:{target}:{method}")
        guess = control_random.choice(population) if population else None
        methods[method] = {"prediction": guess, "ranking": [], "score_margin": None, "relative_margin": None,
                           "population": len(population), "sampling_probability": 1 / len(population) if population else 0.0}
    return methods, scores


def evaluate_predictions(predictions: list[dict], scores: dict, candidates: dict, answers: list[dict]) -> tuple[list[dict], dict]:
    truths = {row["masked_key"]: row for row in answers}
    _require(len(truths) == len(answers) == len(predictions)
             and set(truths) == {row["target"] for row in predictions}, "Evaluation targets do not match answer keys")
    totals = {kind: {method: {"hits": 0, "answered": 0, "mrr_sum": 0.0} for method in METHODS} for kind in candidates}
    counts = Counter(row["subject_type"] for row in predictions)
    evaluated = []
    for row in predictions:
        target, kind = row["target"], row["subject_type"]
        answer = truths[target]
        truth = answer["identified_key"]
        _require(answer["subject_type"] == kind and truth in candidates[kind], "Evaluation truth crosses candidate types")
        private = copy.deepcopy(row)
        private["truth"] = truth
        for method in METHODS:
            result = row["methods"][method]
            guess = result["prediction"]
            _require(guess is None or guess in candidates[kind], "Prediction outside candidate pool")
            hit = guess == truth
            mrr = (paper().evaluate_ranking(scores[target][method], truth, candidates[kind])["mrr"]
                   if method not in ("random_global", "random_2hop") else None)
            private["methods"][method]["evaluation"] = {"hit": hit, "mrr": mrr}
            total = totals[kind][method]
            total["hits"] += int(hit)
            total["answered"] += int(guess is not None)
            total["mrr_sum"] += mrr or 0.0
        evaluated.append(private)
    summary = {}
    for kind in sorted(candidates):
        n = counts[kind]
        _require(n > 0, "No subjects for a candidate pool")
        methods = {}
        for method, total in totals[kind].items():
            hits, answered = total["hits"], total["answered"]
            methods[method] = {"hits": hits, "answered": answered, "abstained": n - answered,
                               "rho": hits / n, "coverage": answered / n,
                               "precision": hits / answered if answered else None,
                               "mrr": total["mrr_sum"] / n if method not in ("random_global", "random_2hop") else None}
        summary[kind] = {"subjects": n, "candidate_count": len(candidates[kind]), "methods": methods}
    return evaluated, summary

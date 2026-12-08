"""Compare known violations with the fixed M2 rankings, inside the evaluator."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from statistics import median

from company_rag.two_key_dataset import STANDARD, destination_for, read_dataset

from .experiment import write_json
from .scoring import build_structures, paper, score_subject
from .two_key_experiment import REPORTS, PRIVATE


def rank_details(scores, truth, candidates):
    actual = scores.get(truth, 0.0)
    higher = sum(scores.get(name, 0.0) > actual for name in candidates if name != truth)
    tied = sum(scores.get(name, 0.0) == actual for name in candidates if name != truth)
    return {"rank_first": higher + 1, "rank_last": higher + tied + 1,
            "midrank": higher + 1 + tied / 2, "higher_candidates": higher, "other_tied_candidates": tied,
            "hit": bool(actual > 0 and higher == 0 and tied == 0)}


def _adjacent(triples):
    neighbors = defaultdict(lambda: defaultdict(set))
    for head, relation, tail in triples:
        neighbors[head][tail].add(relation)
        neighbors[tail][head].add(relation)
    return neighbors


def classified_move(event, right, names, original, observed):
    masked = event["subject"]
    head, relation, tail = event["after"]
    left_neighbor = tail if head == masked else head
    in_multi_pair = bool(original[right][left_neighbor] - {relation})
    correct_bridge = bool(observed[right].get(left_neighbor, set()) - {relation})
    others = observed[left_neighbor].keys() & names - {right}
    if left_neighbor in names - {right}:
        others.add(left_neighbor)
    category = "correct_multi_bridge" if correct_bridge else "only_other_people" if others else "no_named_bridge"
    return {"original_multi_relation_pair": in_multi_pair, "category": category,
            "other_names_at_anchor": len(others), "direct_other_person": left_neighbor in names - {right}}


def run_diagnostic():
    seed, corpus = 4242, "15"
    manifest, files = read_dataset(destination_for(seed, STANDARD))
    release = json.loads(files[f"release/{corpus}.json"])
    base = json.loads(files["release/00.json"])
    events = json.loads(files[f"evaluation/move_events/{corpus}.json"])
    violations = json.loads(files[f"evaluation/rule_violations/{corpus}.json"])
    identities = {row["masked_key"]: row["identified_key"] for row in json.loads(files["evaluation/identities.json"])}
    names = set(identities.values())
    candidates = sorted(names)
    graph = build_structures({"entities": release["nodes"], "triples": release["triples"],
                              "candidates": {"employee": candidates}})["employee"]
    scored_path = REPORTS / "two_key_grid_4242.json"
    scored_sha = sha256(scored_path.read_bytes()).hexdigest()
    outcomes = json.loads((PRIVATE / "4242/outcomes.json").read_bytes())["corpora"][corpus]
    old, new = _adjacent(base["triples"]), _adjacent(release["triples"])
    events_by_owner = defaultdict(list)
    methods = ("resource_allocation", "ppr_pagerank")
    for event in events:
        owner = event["subject"]
        events_by_owner[owner].append({**event, **classified_move(event, identities[owner], names, old, new)})
    details = []
    for witness in violations:
        masked = witness["masked_key"]
        right = identities[masked]
        score = score_subject(graph, masked, paper())
        ranks = {method: rank_details(score[method], right, candidates) for method in methods}
        if any(ranks[method]["hit"] != outcomes[masked][method]["hit"] for method in methods):
            raise ValueError("Kết quả tính lại hạng lệch với strict top-1 của M2.")
        details.append({"masked_key": masked, "correct_name": right, "ranks": ranks,
                        "move_edges": events_by_owner[masked]})

    def summarize_edges(rows):
        categories = Counter(row["category"] for row in rows)
        return {"total_edges": len(rows), "source_multi_relation_edges": sum(row["original_multi_relation_pair"] for row in rows),
                "direct_other_person_edges": sum(row["direct_other_person"] for row in rows),
                **dict.fromkeys(("correct_multi_bridge", "only_other_people", "no_named_bridge"), 0), **categories}

    rank_stats = {}
    for method in methods:
        rows = [row["ranks"][method] for row in details]
        rank_stats[method] = {"violators": len(rows), "correct_unique_top_1": sum(row["hit"] for row in rows),
                              "all_subjects_hits_already_scored": sum(row[method]["hit"] for row in outcomes.values()),
                              "first_place_ties": sum(row["rank_first"] == 1 and row["other_tied_candidates"] > 0 for row in rows),
                              "top_five_possible": sum(row["rank_first"] <= 5 for row in rows),
                              "median_midrank": median(row["midrank"] for row in rows),
                              "median_higher": median(row["higher_candidates"] for row in rows),
                              "median_tied": median(row["other_tied_candidates"] for row in rows),
                              "median_tied_or_higher": median(row["higher_candidates"] + row["other_tied_candidates"] for row in rows),
                              "max_tied_or_higher": max(row["higher_candidates"] + row["other_tied_candidates"] for row in rows),
                              "rank_first_histogram": dict(sorted(Counter(row["rank_first"] for row in rows).items()))}
    result = {"seed": seed, "corpus": corpus, "candidates": len(candidates), "violations": len(violations),
              "plan_sha256": manifest["plan_sha256"], "m2_grid_sha256": scored_sha, "methods": rank_stats,
              "moved_edges_all_subjects": summarize_edges([row for rows in events_by_owner.values() for row in rows]),
              "moved_edges_for_violators": summarize_edges([edge for row in details for edge in row["move_edges"]]),
              "violators_with_any_correct_multi_bridge": sum(any(edge["category"] == "correct_multi_bridge"
                                                                  for edge in row["move_edges"]) for row in details)}
    write_json(PRIVATE.parent / "m3/diagnostic_4242_15.json", {**result, "records": details})
    write_json(REPORTS / "two_key_m2_rank_diagnostic.json", result)
    return result

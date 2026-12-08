"""Explain the fixed M3 D and E results with aggregate counts."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from statistics import median

from .experiment import write_json
from .scoring import build_structures, paper, score_subject
from .two_key_diagnostic import _adjacent, classified_move, rank_details
from .two_key_experiment import REPORTS
from .two_key_mitigation import PRIVATE, apply_solution, load_case
from .two_key_policy import rule_witnesses


def _graph_scores(release, targets, identities):
    names = sorted(identities.values())
    structures = build_structures({"entities": release["nodes"], "triples": release["triples"],
                                   "candidates": {"employee": names}})["employee"]
    ranks = {}
    for target in targets:
        scores = score_subject(structures, target, paper())["ppr_pagerank"]
        ranks[target] = rank_details(scores, identities[target], names)
    return ranks


def run_followup():
    case = load_case(4242, "standard", "15")
    report_file = REPORTS / "two_key_m3_4242.json"
    frozen = json.loads(report_file.read_bytes())["corpora"]["15"]
    d, _ = apply_solution(case.release, case.base, case.journal, "D", case.plan["policy"])
    e, _ = apply_solution(case.release, case.base, case.journal, "E", case.plan["policy"])
    identities = {row["masked_key"]: row["identified_key"] for row in case.base.identities}
    names = set(identities.values())
    original = _adjacent(case.base.triples)
    observed = _adjacent(case.release["triples"])
    after_d = _adjacent(d["triples"])
    prior_violations = {row["masked_key"] for row in rule_witnesses(case.release, case.base.identities, case.journal)}
    later_violations = {row["masked_key"] for row in rule_witnesses(d, case.base.identities, [])}
    assert (len(prior_violations), len(later_violations)) == (frozen["scopes"]["none"]["before"]["violations"],
                                                            frozen["proposals"]["D"]["after"]["none"]["violations"])
    new_targets = later_violations - prior_violations
    by_relation, pairs, values = defaultdict(set), defaultdict(set), defaultdict(set)
    new_witnesses = {}
    for target in sorted(new_targets):
        right = identities[target]
        old_edges = observed[target]
        shared = after_d[target].keys() & after_d[right].keys() - {target, right}
        rows = []
        for value in sorted(shared):
            changed = after_d[target][value] - old_edges.get(value, set())
            for left_relation in sorted(changed):
                by_relation[left_relation].add(target)
                for right_relation in sorted(after_d[right][value]):
                    pairs[left_relation, right_relation].add(target)
                    values[left_relation, right_relation, value].add(target)
                    rows.append([left_relation, right_relation, value])
        if not rows:
            raise ValueError("Vi phạm mới của D thiếu cạnh tổng quát hóa làm chứng.")
        new_witnesses[target] = rows

    removed = set(map(tuple, case.release["triples"])) - set(map(tuple, e["triples"]))
    removed_rows = [row for row in case.journal if tuple(row["after"]) in removed]
    assert len(removed_rows) == len(removed)
    ranked_before = _graph_scores(case.release, identities, identities)
    ranked_after = _graph_scores(e, identities, identities)
    first = {key for key, row in ranked_before.items() if row["hit"]}
    last = {key for key, row in ranked_after.items() if row["hit"]}
    expected = frozen["scopes"]["none"]["before"]["methods"]["ppr_pagerank"]["hits"], frozen["proposals"]["E"]["after"]["none"]["methods"]["ppr_pagerank"]["hits"]
    assert (len(first), len(last)) == expected
    gains = last - first
    all_removed = Counter()
    gained_removed = Counter()
    by_owner = defaultdict(list)
    for row in removed_rows:
        owner = row["subject"]
        classification = classified_move(row, identities[owner], names, original, observed)
        all_removed[classification["category"]] += 1
        if owner in gains:
            gained_removed[classification["category"]] += 1
        by_owner[owner].append({**row, **classification})
    result = {"seed": 4242, "corpus": "15", "m3_sha256": sha256(report_file.read_bytes()).hexdigest(),
              "D": {"before_violations": len(prior_violations), "after_violations": len(later_violations),
                    "new_violators": len(new_targets), "removed_violators": len(prior_violations - later_violations),
                    "new_by_generalized_relation": {key: len(items) for key, items in by_relation.items()},
                    "new_by_relation_pair": [{"masked_relation": left, "identified_relation": right, "people": len(items)}
                                             for (left, right), items in sorted(pairs.items(), key=lambda x: (-len(x[1]), x[0]))],
                    "new_by_relation_and_equal_value": [{"masked_relation": left, "identified_relation": right,
                                                        "shared_value": value, "people": len(items)}
                                                       for (left, right, value), items in sorted(values.items(), key=lambda x: (-len(x[1]), x[0]))]},
              "E": {"removed_edges": len(removed), "removed_by_m2_category": dict(all_removed),
                    "ppr_hits_before": len(first), "ppr_hits_after": len(last), "ppr_new_hits": len(gains),
                    "ppr_lost_hits": len(first - last), "new_hits_with_own_edge_removed": sum(key in by_owner for key in gains),
                    "removed_by_m2_category_among_new_hits": dict(gained_removed),
                    "new_hits_median_midrank_before": median(ranked_before[key]["midrank"] for key in gains)}}
    write_json(REPORTS / "two_key_m3_followup.json", result)
    write_json(PRIVATE / "followup_4242_15.json", {"D": new_witnesses, "E": {key: {"removed": by_owner.get(key, []),
               "before": ranked_before[key], "after": ranked_after[key]} for key in sorted(gains | (first - last))}})
    return {"report": "reports/v3/two_key_m3_followup.json", "D": {key: value for key, value in result["D"].items()
            if key in {"new_violators", "removed_violators", "new_by_generalized_relation"}}, "E": result["E"]}

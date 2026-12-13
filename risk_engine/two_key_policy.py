"""Offline release checks and utility for the simulated-company two-key model."""
from collections import defaultdict
from statistics import median

from .utility import _query_counts


def masked_ordinary_edges(graph, ordinary_relations):
    masked = {node["id"] for node in graph["nodes"] if node["key_role"] == "masked"}
    return {(head, relation, tail) for head, relation, tail in graph["triples"]
            if relation in ordinary_relations and (head in masked or tail in masked)}


def quarantine_misfiled_edges(graph, relation_labels):
    """Make a release copy by excluding only edges that violate the two-key schema."""
    ordinary = {relation for relation, label in relation_labels.items() if label == "regular"}
    sensitive = {relation for relation, label in relation_labels.items() if label == "sensitive"}
    violations = masked_ordinary_edges(graph, ordinary)
    named = {node["id"] for node in graph["nodes"] if node["type"] == "employee" and node["key_role"] == "identified"}
    violations.update((head, relation, tail) for head, relation, tail in graph["triples"]
                      if relation in sensitive and (head in named or tail in named))
    return {**graph, "triples": [edge for edge in graph["triples"] if tuple(edge) not in violations]}, sorted(violations)


def rule_witnesses(graph, identities, events):
    neighbors = defaultdict(lambda: defaultdict(list))
    moved = {tuple(event["after"]) for event in events}
    for head, relation, tail in graph["triples"]:
        triple = (head, relation, tail)
        neighbors[head][tail].append((relation, triple in moved))
        neighbors[tail][head].append((relation, triple in moved))
    rows = []
    for identity in identities:
        masked, identified = identity["masked_key"], identity["identified_key"]
        left, right = neighbors[masked], neighbors[identified]
        shared = sorted((left.keys() & right.keys()) - {masked, identified})
        if shared:
            rows.append({"masked_key": masked, "identified_key": identified,
                         "common_neighbors": [{"node": node, "masked_edges": [list(edge) for edge in sorted(left[node])],
                                               "identified_relations": sorted({rel for rel, _ in right[node]})}
                                              for node in shared]})
    return rows


def release_utility(graph, base, plan):
    """Count facts in their forward direction. A reverse-direction triple (v3.3) keeps its fact on the named side."""
    named = {row["identified_key"] for row in base.identities}
    masked = {row["masked_key"] for row in base.identities}
    forward = {reverse: relation for relation, reverse in getattr(base, "inverses", {}).items()}
    expected_facts = {triple for triple in base.triples if triple[1] in base.ordinary_relations
                      and triple[1] not in forward}
    observed = set()
    for head, relation, tail in map(tuple, graph["triples"]):
        if relation not in base.ordinary_relations:
            continue
        if relation in forward:
            if tail in named and head not in masked:
                observed.add((tail, forward[relation], head))
        elif head in named:
            observed.add((head, relation, tail))
    query_plan = plan["utility"]
    unavailable = set(query_plan["unanswerable_cross_key_queries"])
    answerable = [query for query in query_plan["queries"] if query["id"] not in unavailable]
    expected = _query_counts(expected_facts, answerable)
    actual = _query_counts(observed, answerable)
    errors, summaries = [], []
    for query in query_plan["queries"]:
        key = query["id"]
        if key in unavailable:
            summaries.append({"query": key, "status": "unanswerable", "reason": "requires_cross_key_link",
                              "median_relative_error": None})
            continue
        truth, visible = expected[key], actual[key]
        query_errors = [abs(visible[cell] - count) / count for cell, count in truth.items()]
        errors.extend(query_errors)
        summaries.append({"query": key, "status": "answerable", "source_cells": len(truth),
                          "release_cells": len(visible), "median_relative_error": median(query_errors) if query_errors else None,
                          "max_relative_error": max(query_errors, default=None),
                          "zero_source_absolute_error": sum(count for cell, count in visible.items() if cell not in truth)})
    exact = len(expected_facts & observed)
    return {"ordinary_facts": len(expected_facts), "exact_ordinary_facts": exact,
            "retained_ordinary_fraction": exact / len(expected_facts) if expected_facts else 0.0,
            "median_relative_error": median(errors) if errors else None,
            "unanswerable_query_count": len(unavailable), "query_count": len(summaries), "queries": summaries}


def release_gate(graph, base, utility, violation_count, policy, *, approved=False):
    masked = {row["masked_key"] for row in base.identities}
    flags = sum(relation in base.ordinary_relations and (head in masked or tail in masked)
                for head, relation, tail in graph["triples"])
    limits = policy["release_gate"]
    error = utility["median_relative_error"]
    checks = {"strict": violation_count <= limits["max_strict_violations"],
              "schema": flags <= limits["max_schema_flags"],
              "retained": utility["retained_ordinary_fraction"] >= limits["minimum_retained_ordinary_fraction"],
              "relative_error": error is not None and error <= limits["max_median_relative_error"],
              "approval": approved or not limits["requires_steward_approval"]}
    return {"passed": all(checks.values()), "checks": checks, "strict_violations": violation_count,
            "schema_flags": flags, "median_relative_error": error,
            "unanswerable_query_count": utility["unanswerable_query_count"], "query_count": utility["query_count"]}

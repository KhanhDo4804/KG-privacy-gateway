"""Controlled release interventions evaluated against the same public graph and answers."""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256

from company_rag.v3_dataset import REGULAR_RELATIONS
from .experiment import V3_METHODS, assess
from .mitigation import apply_changes, release_gate
from .utility import QUERY_FIELDS, utility


GENERALIZE = {"born_in": "commune_in_province", "has_skill": "skill_in_group", "joined_year": None}
DEFAULT_RARE_DEGREE = 2


@dataclass(frozen=True)
class Intervention:
    id: str
    strategy: str
    relation: str | None = None


def interventions(release, level, errors):
    present = {fact[1] for fact in release["triples"]}
    if level == "L3":
        return [
            *(Intervention(f"remove-{relation}", "suppress", relation)
              for relation in sorted(present & REGULAR_RELATIONS)),
            *(Intervention(f"generalize-{relation}", "generalize", relation)
              for relation in sorted(present & GENERALIZE.keys())),
            Intervention("rare-anchors", "suppress"),
            Intervention("shared-projects", "rekey"),
        ]
    return [Intervention(f"fix-{row['relation']}", "relabel", row["relation"])
            for row in errors if row["corpus"] == level]


def required_relations(queries, selected):
    return {QUERY_FIELDS[field] for query in queries if query["id"] in selected for field in query["group_by"]}


def apply_intervention(release, public, option, *, rare_degree=DEFAULT_RARE_DEGREE):
    facts = sorted(map(tuple, release["triples"]))
    registry = {node["id"]: node for node in release["nodes"]}
    published = {node["id"] for node in public["nodes"]}
    extra = {}
    replacements = {}
    removed = set()
    if option.strategy == "rekey":
        shared = sorted(node for node in registry.keys() & published if registry[node]["type"] in {"project", "client"})
        for node in shared:
            digest = sha256(f"company-v31/r8/{node}".encode()).hexdigest()[:20].upper()
            replacement = f"PRIVATE_ANCHOR_{digest}"
            if replacement in registry or replacement in published or replacement in extra:
                raise ValueError("ID thực thể riêng trùng với ID đã có.")
            replacements[node] = replacement
            extra[replacement] = {**registry[node], "id": replacement, "label": replacement}
    elif option.strategy == "generalize":
        relation = option.relation
        parents = {head: tail for head, edge, tail in facts if edge == GENERALIZE[relation]}
        for _, edge, tail in facts:
            if edge == relation and tail in parents:
                replacements[tail] = parents[tail]
            if edge == relation == "joined_year" and tail.startswith("YEAR_") and tail[5:].isdigit():
                start = int(tail[5:]) // 3 * 3
                band = f"YEAR_RANGE_{start}_{start + 2}"
                replacements[tail] = band
                extra[band] = {"id": band, "label": band, "type": "year", "key_role": "value"}
    elif option.relation is not None:
        removed = {fact for fact in facts if fact[1] == option.relation}
    else:
        neighbors = {}
        for head, _, tail in set(facts) | set(map(tuple, public["triples"])):
            neighbors.setdefault(head, set()).add(tail)
            neighbors.setdefault(tail, set()).add(head)
        removed = {fact for fact in facts if fact[1] in REGULAR_RELATIONS and fact[2] in published
                   and registry[fact[2]]["key_role"] == "value" and len(neighbors[fact[2]]) <= rare_degree}

    changes = []
    for head, relation, tail in facts:
        before = head, relation, tail
        if before in removed:
            changes.append({"before": before, "after": None})
        elif option.strategy == "rekey" and (head in replacements or tail in replacements):
            changes.append({"before": before, "after": (replacements.get(head, head), relation, replacements.get(tail, tail))})
        elif option.strategy == "generalize" and relation == option.relation and tail in replacements:
            changes.append({"before": before, "after": (head, relation, replacements[tail])})
    return apply_changes(release, changes, extra.values()), changes


def evaluate(release, public, *, data, identities, seed, level, exposure, policy=None):
    utility_result = utility(release, data["source.json"], identities, data["plan.json"])
    metrics, rows = assess(release, public, seed=seed, level=level, exposure=exposure, ks=(2,),
                           policy=policy or data["policy/policy.json"], release_ids=identities,
                           public_ids=data["evaluation/public_identity.json"], utility_result=utility_result)
    return metrics[0], rows


def difference(before, after):
    def delta_metric(previous, current, key):
        first, last = previous[key], current[key]
        return None if first is None or last is None else last - first

    old_utility, new_utility = before["utility"], after["utility"]
    old_exposure, new_exposure = before["sensitive_exposure"], after["sensitive_exposure"]
    old_queries = {row["query"]: row for row in old_utility["queries"]}
    informative = after["violations"]["informative"]["count"] - before["violations"]["informative"]["count"]
    return {
        "informative": informative,
        "informative_fraction": informative / before["subjects"],
        "rho": {name: after["methods"][name]["rho"] - before["methods"][name]["rho"] for name in V3_METHODS},
        "sensitive_linkage": {name: new_exposure["by_linkage"][name]["attributes"]
                              - old_exposure["by_linkage"][name]["attributes"] for name in V3_METHODS},
        "homogeneity": {name: value - old_exposure["homogeneity"][name]
                        for name, value in new_exposure["homogeneity"].items()},
        "retained": delta_metric(old_utility, new_utility, "retained_ordinary_fraction"),
        "query_error": delta_metric(old_utility, new_utility, "median_relative_error"),
        "queries": [{"query": row["query"], **{key: delta_metric(old_queries[row["query"]], row, key)
                    for key in ("median_relative_error", "max_relative_error", "zero_source_absolute_error")}}
                    for row in new_utility["queries"]],
    }


def measure(release, public, before, options, evaluation, *, rare_degree=DEFAULT_RARE_DEGREE):
    results = []
    for option in options:
        changed, changes = apply_intervention(release, public, option, rare_degree=rare_degree)
        after = evaluation(changed)[0] if changes else before
        results.append({"id": option.id, "strategy": option.strategy, "relation": option.relation,
                        "changes": len(changes), "affected_relations": sorted({fact["before"][1] for fact in changes
                                                                              if fact["before"][1] in REGULAR_RELATIONS}),
                        "delta": difference(before, after)})
    return results


def rank_proposals(rows, required):
    ranked = []
    for row in rows:
        strategy, relation = row["strategy"], row["relation"]
        if strategy == "suppress" and relation is not None and relation in required:
            continue
        if strategy == "generalize" and relation not in required:
            continue
        benefit = -row["delta"]["informative_fraction"]
        if not row["changes"] or benefit <= 0:
            continue
        loss = max(0, -row["delta"]["retained"])
        ranked.append({**row, "gain_per_loss": benefit / loss if loss else None})
    return sorted(ranked, key=lambda row: (row["gain_per_loss"] is not None, -(row["gain_per_loss"] or 0),
                                          row["delta"]["informative"], row["id"]))


def greedy(release, public, before, ranked, evaluation, policy, *, rare_degree=DEFAULT_RARE_DEGREE):
    accepted = []
    available = ranked
    current, metrics = release, before
    if release_gate(before, evaluation(release)[1], policy)["passed"]:
        return current, accepted, "gate_met"
    while available:
        rejected = []
        for row in available:
            option = Intervention(row["id"], row["strategy"], row["relation"])
            changed, changes = apply_intervention(current, public, option, rare_degree=rare_degree)
            if not changes:
                continue
            trial, rows = evaluation(changed)
            if trial["violations"]["informative"]["count"] < metrics["violations"]["informative"]["count"]:
                accepted.append(row["id"])
                current, metrics = changed, trial
                if release_gate(trial, rows, policy)["passed"]:
                    return current, accepted, "gate_met"
                available = rejected + available[available.index(row) + 1:]
                break
            rejected.append(row)
        else:
            break
    return current, accepted, "no_further_improvement"


def release_diff(before, after):
    old, new = set(map(tuple, before["triples"])), set(map(tuple, after["triples"]))
    nodes_before = {row["id"] for row in before["nodes"]}
    changes = [{"before": row, "after": None} for row in sorted(old - new)]
    changes.extend({"before": None, "after": row} for row in sorted(new - old))
    return changes, [row for row in after["nodes"] if row["id"] not in nodes_before]

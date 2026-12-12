"""Due diligence for an acquisition: a fully masked release checked against the buyer's public KG.

The simulated company sends the buyer an employee census at level L2 of the v3.1 data: every employee is only an
`ANO_` key, with the fields due diligence needs. The buyer links it to profiles it collected itself.

Runs inside the trusted zone because scoring needs the answer key. It uses the paper's rule (two keys
of the same person must not share a neighbour, i.e. one intermediate node) and the paper's nine
methods only. It writes aggregates to `data/public/company_deal/<seed>/summary.json` and the release after the
approved package (ANO_ keys only, like the L2 release itself) to `release_after.json` beside it.
"""
from __future__ import annotations

from collections import Counter
from hashlib import sha256
import math
from pathlib import Path
from statistics import median

from company_rag.v3_dataset import (
    DEFAULT_OUTPUT, EXPOSURE_LEVELS, REGULAR_RELATIONS, ROOT, SENSITIVE_RELATIONS, json_bytes, load_dataset,
)
from company_rag.v3_graphs import identity_rows
from company_rag.v3_source import ordinary_facts, sensitive_facts
from fb15k_demo.baselines import STRUCTURAL
from .ablation import Intervention, apply_intervention
from .experiment import assess, truths, write_json
from .mitigation import apply_changes
from .scoring import METHODS
from .utility import _query_counts
from .v3 import AssessmentGraph


VERSION = 1
LEVEL = "L2"
COMPARISON_LEVELS = ("L1", "L3")
RULE_K = 1
MAIN_EXPOSURE = "mid"
ATTACK_EXPOSURES = ("low", "mid", "high")
CONTROL = "random_2hop"
EXCLUDED_QUERIES = frozenset({"headcount_by_branch_hometown"})
GENERALIZE_PARENT = {"has_skill": "skill_in_group", "member_of_team": "team_in_department"}
RARE_DEGREE = 2
OUTPUT = ROOT / "data" / "public" / "company_deal"
Z = 1.959963984540054


def wilson(hits: int, total: int) -> list[float] | None:
    if not total:
        return None
    rate = hits / total
    spread = Z * math.sqrt(rate * (1 - rate) / total + Z * Z / (4 * total * total))
    centre = rate + Z * Z / (2 * total)
    scale = 1 + Z * Z / total
    return [max(0.0, (centre - spread) / scale), min(1.0, (centre + spread) / scale)]


def scope_relations(data: dict) -> list[str]:
    levels = data["plan.json"]["release"]["levels"]
    return sorted({relation for level in ("L1", "L2") for relation in levels[level]})


def due_diligence_queries(plan: dict) -> list[dict]:
    return [query for query in plan["utility"]["queries"] if query["id"] not in EXCLUDED_QUERIES]


def source_facts(source: dict) -> tuple[set, set]:
    """Every ordinary and every sensitive fact of the source employees, keyed by employee id."""
    employees = source["employees"]
    return ({fact for employee in employees for fact in ordinary_facts(employee)},
            {fact for employee in employees for fact in sensitive_facts(employee)})


def scoped_utility(release: dict, data: dict, identities: list[dict], scope: set[str],
                   facts: tuple[set, set] | None = None) -> dict:
    """Utility for the buyer: facts inside the agreed fields and the due-diligence queries only.

    `facts` (ordinary, sensitive) replaces the source when the original KG comes from Gateway files."""
    every_fact, sensitive = facts if facts is not None else source_facts(data["source.json"])
    ordinary = {fact for fact in every_fact if fact[1] in scope}
    original = every_fact | sensitive
    lookup = {row["masked_key"]: row["employee_id"] for row in identities}
    observed = {tuple(fact) for fact in release["triples"]}
    decoded = {(lookup.get(head, head), relation, lookup.get(tail, tail)) for head, relation, tail in observed
               if relation in scope}
    queries = due_diligence_queries(data["plan.json"])
    expected, actual = _query_counts(original, queries), _query_counts(observed, queries)
    rows, errors = [], []
    for query in queries:
        base, current = expected[query["id"]], actual[query["id"]]
        cell_errors = [abs(current[key] - count) / count for key, count in base.items()]
        # A field generalized to its parent still answers the question, at a coarser grain.
        status = "lost" if not current else "coarse" if not current.keys() & base.keys() else "exact"
        if status == "exact":
            errors.extend(cell_errors)
        rows.append({"query": query["id"], "status": status,
                     "median_relative_error": median(cell_errors) if status == "exact" and cell_errors else None})
    return {"ordinary_facts": len(ordinary), "exact_ordinary_facts": len(ordinary & decoded),
            "retained_ordinary_fraction": len(ordinary & decoded) / len(ordinary) if ordinary else 0.0,
            "median_relative_error": median(errors) if errors else None, "queries": rows}


def expected_control(release: dict, public: dict, data: dict, identities: list[dict]) -> float:
    """Expected hits of the paper's two-hop random control: a uniform pick among profiles sharing a neighbour.

    The control's single seeded draw moves with every release. Its expectation does not, so the gate uses it.
    """
    graph = AssessmentGraph(release, public, data["policy/policy.json"]["hub_fraction"])
    return _expected_control(graph, truths(graph, identities, data["evaluation/public_identity.json"]))


def _expected_control(graph: AssessmentGraph, gold: dict) -> float:
    total = 0.0
    for target in graph.subjects:
        pool = {candidate for anchor in graph.neighbors[target] for candidate in graph.candidate_neighbors[anchor]}
        if pool:
            total += len(gold[target] & pool) / len(pool)
    return total


def summarize(cell: dict, usefulness: dict, thresholds: dict, control: float) -> dict:
    total = cell["subjects"]
    methods = {}
    for name in METHODS:
        row = cell["methods"][name]
        methods[name] = {"hits": row["hits"], "answered": row["answered"], "rho": row["rho"],
                         "wilson_95": wilson(row["hits"], total), "coverage": row["coverage"],
                         "precision": row["precision"], "mrr": row["mrr"],
                         "sensitive_facts_disclosed": cell["sensitive_exposure"]["by_linkage"][name]["attributes"]}
    strongest = max(STRUCTURAL, key=lambda name: (methods[name]["hits"], -STRUCTURAL.index(name)))
    checks = {
        "exploitation": methods[strongest]["hits"] <= control,
        "queries": all(row["status"] == "coarse" or (row["status"] == "exact" and row["median_relative_error"]
                                                      <= thresholds["max_median_relative_error"])
                       for row in usefulness["queries"]),
    }
    return {"subjects": total, "candidates": cell["candidates"],
            "violations": cell["violations"]["strict"]["count"], "methods": methods, "strongest": strongest,
            "control": CONTROL, "control_expected": round(control, 6), "excess": round(methods[strongest]["hits"] - control, 6),
            "utility": usefulness, "checks": checks, "technical_gate": all(checks.values())}


class Evaluator:
    """Scores any release built from the L2 census against one public KG."""

    def __init__(self, data: dict, seed: int, *, identities: list[dict] | None = None,
                 facts: tuple[set, set] | None = None):
        """`identities` and `facts` replace the source when the release and original KG come from Gateway files;
        `data` then needs only the plan, the policy and the public KG side."""
        self.data, self.seed = data, seed
        self.identities = identities if identities is not None else identity_rows(data["source.json"], seed)
        self.facts = facts if facts is not None else source_facts(data["source.json"])
        self.policy = data["policy/policy.json"]
        self.thresholds = self.policy["release_gate"]
        self.scope = set(scope_relations(data))

    def __call__(self, release: dict, exposure: str, label: str, *, exposed: bool = False):
        """Scored aggregates of one release. With `exposed`, also the sorted `ANO_` keys the strongest structural
        method links to a profile of the right person (trusted zone only)."""
        usefulness = scoped_utility(release, self.data, self.identities, self.scope, self.facts)
        metrics, rows = assess(release, self.data[f"public_web/{exposure}.json"], seed=self.seed, level=label,
                               exposure=exposure, ks=(RULE_K,), policy=self.policy, release_ids=self.identities,
                               public_ids=self.data["evaluation/public_identity.json"], utility_result={})
        public = self.data[f"public_web/{exposure}.json"]
        graph = AssessmentGraph(release, public, self.policy["hub_fraction"])
        gold = truths(graph, self.identities, self.data["evaluation/public_identity.json"])
        summary = summarize(metrics[0], usefulness, self.thresholds, _expected_control(graph, gold))
        if not exposed:
            return summary
        method = summary["strongest"]
        hits = sorted(row["target"] for row in rows if row["methods"][method]["prediction"] in gold[row["target"]])
        if len(hits) != summary["methods"][method]["hits"]:
            raise ValueError("Danh sách mã bị nối đúng không khớp số đúng.")
        return summary, hits


def risk_sources(data: dict, release: dict, exposure: str, seed: int) -> dict:
    """Aggregate, per paper rule, which released field, shared anchor and public channel join the two sides."""
    graph = AssessmentGraph(release, data[f"public_web/{exposure}.json"], data["policy/policy.json"]["hub_fraction"])
    gold = truths(graph, identity_rows(data["source.json"], seed), data["evaluation/public_identity.json"])
    allowed = EXPOSURE_LEVELS[:EXPOSURE_LEVELS.index(exposure) + 1]
    channels = {row["entity_id"]: row["channel"] for row in data["public_web/entity_aliases.json"]
                if row["alias_type"] == "profile_name" and row["first_exposure"] in allowed}
    by_field, by_anchor, by_channel = Counter(), Counter(), Counter()
    linked = 0
    for target in graph.subjects:
        profiles = gold[target]
        fields, anchors, routes = set(), set(), set()
        for anchor in graph.neighbors[target]:
            touching = [profile for profile in profiles if anchor in graph.neighbors[profile]]
            if not touching:
                continue
            anchors.add(anchor)
            fields.update(relation for _, relation, _ in graph.evidence[target, anchor])
            routes.update(channels.get(profile, "unknown") for profile in touching)
        if anchors:
            linked += 1
            by_field.update(fields)
            by_anchor.update(anchors)
            by_channel.update(routes)
    top = sorted(by_anchor.items(), key=lambda item: (-item[1], item[0]))[:12]
    return {
        "subjects": len(graph.subjects), "linked": linked,
        "fields": [{"key": key, "subjects": count} for key, count in sorted(by_field.items(), key=lambda item: (-item[1], item[0]))],
        "anchors": [{"key": key, "label": graph.nodes[key]["label"], "type": graph.nodes[key]["type"],
                     "degree": graph.degree[key], "subjects": count} for key, count in top],
        "channels": [{"key": key, "subjects": count} for key, count in sorted(by_channel.items(), key=lambda item: (-item[1], item[0]))],
    }


def options(release: dict) -> list[Intervention]:
    present = {fact[1] for fact in release["triples"]}
    return [
        *(Intervention(f"remove-{relation}", "suppress", relation) for relation in sorted(present & REGULAR_RELATIONS)),
        *(Intervention(f"generalize-{relation}", "generalize", relation)
          for relation in sorted(present & (GENERALIZE_PARENT.keys() | {"joined_year"}))),
        Intervention("rare-anchors", "suppress"),
        Intervention("shared-projects", "rekey"),
    ]


def apply_option(release: dict, public: dict, option: Intervention) -> tuple[dict, int]:
    if option.strategy != "generalize":
        changed, changes = apply_intervention(release, public, option, rare_degree=RARE_DEGREE)
        return changed, len(changes)
    facts = sorted(map(tuple, release["triples"]))
    extra, replacements = {}, {}
    if option.relation == "joined_year":
        for _, relation, tail in facts:
            if relation == "joined_year" and tail.startswith("YEAR_") and tail[5:].isdigit():
                start = int(tail[5:]) // 3 * 3
                band = f"YEAR_RANGE_{start}_{start + 2}"
                replacements[tail] = band
                extra[band] = {"id": band, "label": band, "type": "year", "key_role": "value"}
    else:
        parent_edge = GENERALIZE_PARENT[option.relation]
        replacements = {head: tail for head, relation, tail in facts if relation == parent_edge}
    changes = [{"before": fact, "after": (fact[0], fact[1], replacements[fact[2]])}
               for fact in facts if fact[1] == option.relation and fact[2] in replacements]
    return apply_changes(release, changes, extra.values()), len(changes)


def risk(summary: dict) -> int:
    return summary["methods"][summary["strongest"]]["hits"]


def excess(summary: dict) -> float:
    """Hits of the strongest structural method beyond what the two-hop random control expects."""
    return summary["excess"]


def disclosed(summary: dict) -> int:
    return max(summary["methods"][name]["sensitive_facts_disclosed"] for name in STRUCTURAL)


def raises_risk(before: dict, after: dict) -> bool:
    """The strongest structural method finds more people, or more sensitive facts leak."""
    return risk(after) > risk(before) or disclosed(after) > disclosed(before)


def utility_ok(summary: dict) -> bool:
    return summary["checks"]["queries"]


def single_options(base_release: dict, public: dict, before: dict, evaluate, exposure: str) -> list[dict]:
    rows = []
    for option in options(base_release):
        changed, count = apply_option(base_release, public, option)
        after = evaluate(changed, exposure, option.id) if count else before
        rows.append({"id": option.id, "strategy": option.strategy, "relation": option.relation, "changes": count,
                     "after": after, "raises_risk": raises_risk(before, after),
                     "reduction": round(excess(before) - excess(after), 6),
                     "retained_loss": before["utility"]["retained_ordinary_fraction"] - after["utility"]["retained_ordinary_fraction"]})
    return rows


def rank(rows: list[dict]) -> list[str]:
    """Order by risk removed per share of facts lost. Options that raise risk or change nothing are left out."""
    useful = [row for row in rows if row["changes"] and row["reduction"] > 0 and not row["raises_risk"]]

    def key(row):
        loss = max(row["retained_loss"], 0.0)
        return (not utility_ok(row["after"]), -(row["reduction"] / loss if loss else math.inf), -row["reduction"], row["id"])

    return [row["id"] for row in sorted(useful, key=key)]


def greedy(base_release: dict, public: dict, before: dict, ranked: list[str], evaluate, exposure: str) -> dict:
    """Apply ranked options one by one while risk falls and the utility checks keep holding."""
    current, metrics, selected = base_release, before, []
    remaining = list(ranked)
    stop = "technical_gate_met" if before["technical_gate"] else "no_option_keeps_utility"
    while remaining and not metrics["technical_gate"]:
        for identifier in list(remaining):
            option = next(item for item in options(base_release) if item.id == identifier)
            changed, count = apply_option(current, public, option)
            if not count:
                remaining.remove(identifier)
                continue
            trial = evaluate(changed, exposure, "+".join([*selected, identifier]))
            if excess(trial) < excess(metrics) and not raises_risk(metrics, trial) and (utility_ok(trial) or not utility_ok(metrics)):
                selected.append(identifier)
                remaining.remove(identifier)
                current, metrics = changed, trial
                break
        else:
            break
    if metrics["technical_gate"]:
        stop = "technical_gate_met"
    return {"selected": selected, "stop": stop, "release": current, "after": metrics}


def run(seed: int, *, folder: Path | None = None, out: Path | None = None, progress=print) -> dict:
    manifest, data = load_dataset(folder or DEFAULT_OUTPUT / str(seed))
    if manifest["seed"] != seed:
        raise ValueError("Seed không khớp manifest.")
    evaluate = Evaluator(data, seed)
    base = data[f"release/{LEVEL}.json"]
    cells, sources, levels = {}, {}, {}
    for exposure in EXPOSURE_LEVELS:
        cells[exposure] = evaluate(base, exposure, LEVEL)
        if exposure != "none":
            sources[exposure] = risk_sources(data, base, exposure, seed)
        progress(f"{LEVEL} {exposure}: {risk(cells[exposure])} / {cells[exposure]['subjects']} · đối chứng {cells[exposure]['control_expected']:.1f}")
    for level in COMPARISON_LEVELS:
        levels[level] = {exposure: evaluate(data[f"release/{level}.json"], exposure, level) for exposure in ATTACK_EXPOSURES}
    public = data[f"public_web/{MAIN_EXPOSURE}.json"]
    rows = single_options(base, public, cells[MAIN_EXPOSURE], evaluate, MAIN_EXPOSURE)
    progress(f"{len(rows)} lựa chọn giảm thiểu đã chấm ở e = {MAIN_EXPOSURE}")
    ranked = rank(rows)
    chain = greedy(base, public, cells[MAIN_EXPOSURE], ranked, evaluate, MAIN_EXPOSURE)
    robustness = {exposure: (chain["after"] if exposure == MAIN_EXPOSURE else
                             evaluate(chain["release"], exposure, "greedy")) for exposure in ATTACK_EXPOSURES}
    progress(f"Chuỗi tham lam: {chain['selected']} · {chain['stop']}")
    summary = {
        "version": VERSION, "seed": seed, "level": LEVEL, "rule": "one_intermediate_node",
        "plan_sha256": manifest["plan_sha256"], "main_exposure": MAIN_EXPOSURE,
        "scope": {"regular": scope_relations(data), "sensitive": sorted(SENSITIVE_RELATIONS)},
        "queries": [query["id"] for query in due_diligence_queries(data["plan.json"])],
        "thresholds": {"max_median_relative_error": evaluate.thresholds["max_median_relative_error"]},
        "public_profiles": {exposure: sum(node["type"] == "public_person" for node in data[f"public_web/{exposure}.json"]["nodes"])
                            for exposure in EXPOSURE_LEVELS},
        "release_counts": {"subjects": len(evaluate.identities), "triples": len(base["triples"])},
        "cells": cells, "sources": sources, "levels": levels,
        "options": [{key: value for key, value in row.items()} for row in rows],
        "ranking": ranked,
        "greedy": {"selected": chain["selected"], "stop": chain["stop"], "after": robustness},
    }
    folder_out = (out or OUTPUT) / str(seed)
    write_json(folder_out / "release_after.json", chain["release"])
    summary["files"] = {
        "release": manifest["files"][f"release/{LEVEL}.json"]["sha256"],
        "public_web": {exposure: manifest["files"][f"public_web/{exposure}.json"]["sha256"] for exposure in EXPOSURE_LEVELS},
        "release_after": sha256(json_bytes(chain["release"])).hexdigest(),
    }
    write_json(folder_out / "summary.json", summary)
    return summary

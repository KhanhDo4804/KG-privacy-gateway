"""Propose, evaluate and re-audit offline mitigations for simulated-company two-key releases."""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from hashlib import sha256
import json
import math
from statistics import median

from company_rag.two_key_dataset import STANDARD, build_base, destination_for, plan_path, read_dataset
from company_rag.v3_dataset import ROOT, json_bytes
from company_rag.v3_graphs import _rng
from company_rag.v3_source import sensitive_facts

from .experiment import write_json
from .risk_sources import CHANNEL_GUIDANCE
from .two_key_experiment import EXPOSURES, METHODS, REPORTS, UPPER_BOUND, channel_counts, public_merge, score_graph, summarize_methods, wilson
from .two_key_policy import masked_ordinary_edges, release_gate, release_utility, rule_witnesses
from .utility import _query_counts


PRIVATE = ROOT / "data/private/risk_v3_2/m3"
CORPORA = ("15", "fix3")
SCOPES = ("none", "high")
GRAPH_SOLUTIONS = tuple("ABCDE")
# L and M exist only for releases that export organisational relations in both directions (v3.3).
INVERSE_SOLUTIONS = tuple("LM")
SOLUTIONS = (*GRAPH_SOLUTIONS, *"GHIJK")
LABELS = {"A": "Sửa nhãn", "B": "Lược bỏ", "C": "Tách khóa phía ANO_", "D": "Tổng quát hóa",
          "E": "Lược bỏ anchor hiếm", "G": "Kiểm tra schema", "H": "Kiểm tra mẫu nhãn",
          "I": "Cổng kiểm toán", "J": "Khuyến nghị quản trị", "K": "Bảng số liệu tổng hợp",
          "L": "Xuất một chiều", "M": "Gán nhãn theo cặp"}


def graph_solutions(base):
    return (*GRAPH_SOLUTIONS, *INVERSE_SOLUTIONS) if getattr(base, "inverses", None) else GRAPH_SOLUTIONS


def solutions_for(base):
    return (*graph_solutions(base), *"GHIJK")
PARENT_RELATIONS = {"commune_in_province", "skill_in_group", "team_in_department"}


def digest(value):
    return sha256(json_bytes(value)).hexdigest()


def masked_ordinary(graph, base):
    """Detect schema flags using published node roles and relation labels only."""
    return masked_ordinary_edges(graph, base.ordinary_relations)


def _ordinary_named_neighbors(graph):
    named = {node["id"] for node in graph["nodes"] if node["key_role"] == "identified"}
    adjacent = defaultdict(set)
    for head, _, tail in graph["triples"]:
        if head in named:
            adjacent[tail].add(head)
        if tail in named:
            adjacent[head].add(tail)
    return adjacent


def apply_solution(graph, base, journal, solution, policy):
    """Return a new proposal graph and aggregate a recorded set of edits."""
    flagged = masked_ordinary(graph, base)
    masked = {row["id"] for row in graph["nodes"] if row["key_role"] == "masked"}
    nodes = {row["id"]: row for row in graph["nodes"]}
    originals = {row["id"]: row for row in base.nodes}
    observed = set(map(tuple, graph["triples"]))
    parents = {h: t for h, relation, t in base.triples if relation in PARENT_RELATIONS}
    neighbors = _ordinary_named_neighbors(graph) if solution == "E" else {}
    changes = Counter()
    kept = Counter()
    if solution == "A":
        restored = {tuple(event["before"]) for event in journal}
        remaining = (observed - flagged) | restored
        # Drop nodes introduced solely by prior proposals in a greedy chain.
        nodes = originals
        changes.update(triple[1] for triple in restored - observed)
    elif solution in INVERSE_SOLUTIONS:
        inverses = getattr(base, "inverses", {})
        if not inverses:
            raise ValueError("L và M chỉ áp dụng cho bản xuất quan hệ hai chiều.")
        reverse = set(inverses.values())
        remaining = set(observed)
        if solution == "L":
            for triple in sorted(observed):
                if triple[1] in reverse:
                    remaining.discard(triple)
                    changes[triple[1]] += 1
        else:
            forward = {value: key for key, value in inverses.items()}
            named_of = {row["masked_key"]: row["identified_key"] for row in base.identities}
            for head, relation, tail in sorted(flagged):
                key = head if head in masked else tail
                other = inverses.get(relation) or forward.get(relation)
                if other is None:
                    continue
                paired = (tail, other, head)
                counterpart = tuple(named_of[key] if node == key else node for node in paired)
                if counterpart in remaining:
                    remaining.discard(counterpart)
                    remaining.add(paired)
                    changes[other] += 1
    elif solution in {"B", "C", "D", "E"}:
        remaining = observed - flagged
        for head, relation, tail in sorted(flagged):
            endpoint = tail if head in masked else head
            replacement = endpoint
            if solution == "C":
                replacement = f"MSK_{digest([endpoint])}"
                nodes.setdefault(replacement, {"id": replacement, "label": replacement, "type": nodes[endpoint]["type"],
                                               "key_role": "value"})
            elif solution == "D":
                replacement = parents.get(endpoint, endpoint)
                if nodes[endpoint]["type"] == "year" and endpoint.startswith("YEAR_") and endpoint[5:].isdigit():
                    lower = int(endpoint[5:]) // 3 * 3
                    upper = lower + 2
                    replacement = f"YEAR_RANGE_{lower}_{upper}"
                    nodes.setdefault(replacement, {"id": replacement, "label": f"{lower}–{upper}",
                                                   "type": "year_range", "key_role": "value"})
            if solution == "B" or (solution == "E" and len(neighbors[endpoint]) <= policy["rare_anchor_max_identified_neighbors"]):
                changes[relation] += 1
                continue
            if replacement == endpoint:
                kept[relation] += 1
            else:
                changes[relation] += 1
            if head in masked:
                remaining.add((head, relation, replacement))
            else:
                remaining.add((replacement, relation, tail))
    else:
        raise ValueError("Chỉ A–E, L và M tạo thay đổi trên đồ thị.")
    expected_untouched = {triple for triple in observed if triple[1] not in base.ordinary_relations}
    if expected_untouched != {triple for triple in remaining if triple[1] not in base.ordinary_relations}:
        raise ValueError("Giải pháp làm thay đổi fact nhạy cảm hoặc cạnh phân cấp.")
    return {"nodes": [nodes[node] for node in sorted(nodes)], "triples": sorted(remaining)}, {
        "changes_by_relation": dict(changes), "unchanged_masked_ordinary_by_relation": dict(kept),
        "triples_removed": len(observed - remaining), "triples_added": len(remaining - observed),
        "graph_changed": observed != remaining}


def schema_audit(graph, base, journal):
    predicted = masked_ordinary(graph, base)
    expected = {tuple(row["after"]) for row in journal}
    true = len(predicted & expected)
    return {"flags": len(predicted), "true_positives": true, "false_positives": len(predicted - expected),
            "false_negatives": len(expected - predicted), "precision": true / len(predicted) if predicted else None,
            "recall": true / len(expected) if expected else None}


def label_sample(graph, base, journal, policy, seed, corpus):
    settings = policy["label_audit"]
    moved = {tuple(row["after"]) for row in journal}
    strata = defaultdict(list)
    for triple in sorted(map(tuple, graph["triples"])):
        if triple[1] in base.ordinary_relations:
            strata[triple[1]].append(triple)
    total = sum(map(len, strata.values()))
    if not total:
        raise ValueError("Không có fact thường để lấy mẫu phân tầng.")
    n = min(total, settings["sample_size"])
    allocation = {relation: n * len(facts) // total for relation, facts in strata.items()}
    order = sorted(strata, key=lambda key: (-(n * len(strata[key]) % total), key))
    for relation in order[:n - sum(allocation.values())]:
        allocation[relation] += 1
    rng = _rng(seed, "m3-label-audit", corpus)
    rows = {key: {"population": len(strata[key]), "sampled": allocation[key],
                  "moved_in_sample": sum(triple in moved for triple in rng.sample(strata[key], allocation[key]))}
            for key in sorted(strata)}
    hits = sum(row["moved_in_sample"] for row in rows.values())
    return {"sample_size": n, "moved_in_sample": hits, "sample_error_rate": hits / n,
            "wilson_95": wilson(hits, n, settings["confidence_level"]), "strata": rows,
            "sample_sizes_for_detection": {str(rate): math.ceil(math.log1p(-settings["target_detection_probability"]) /
                                                                 math.log1p(-rate))
                                           for rate in settings["detection_rates"]}}


def aggregate_tables(base, source, plan):
    """Prepare K tables privately and disclose only utility summaries."""
    options = plan["utility"]
    wanted = options["unanswerable_cross_key_queries"]
    queries = [row for row in options["queries"] if row["id"] in wanted]
    key = {row["identified_key"]: row["employee_id"] for row in base.identities}
    inputs = [(key.get(h, h), relation, key.get(t, t)) for h, relation, t in base.triples
              if relation in base.ordinary_relations]
    inputs.extend(triple for employee in source["employees"] for triple in sensitive_facts(employee))
    truth = _query_counts(inputs, queries)
    limit = plan["policy"]["aggregate_min_cell_count"]
    released, utility = {}, {}
    for name, cells in truth.items():
        table = [{"dimensions": list(cell), "count": count} for cell, count in sorted(cells.items()) if count >= limit]
        released[name] = table
        errors = [int(count < limit) for count in cells.values()]
        utility[name] = {"positive_source_cells": len(cells), "cells_available_after_suppression": len(table),
                         "suppressed_positive_cells": len(cells) - len(table),
                         "fraction_of_positive_cells_available": len(table) / len(cells) if cells else None,
                         "median_relative_error_if_unavailable_counted_as_zero": median(errors) if errors else None,
                         "mean_relative_error_if_unavailable_counted_as_zero": sum(errors) / len(errors) if errors else None,
                         "median_relative_error_of_available_cells": 0.0 if table else None}
    return released, {"minimum_cell_count": limit, "query_utility": utility,
                      "queries_with_at_least_one_available_cell": sum(bool(table) for table in released.values()),
                      "suppression_covers_only_positive_source_cells": True}


@dataclass
class Case:
    manifest: dict
    data: dict
    plan: dict
    base: object
    corpus: str
    release: dict
    journal: list

    @property
    def seed(self):
        return self.manifest["seed"]

    def evaluate(self, graph, exposure, *, approved=False, with_rows=False):
        """Aggregates of one release; with `with_rows`, also the per-subject method outcomes (trusted zone)."""
        if exposure not in ("none", *EXPOSURES):
            raise ValueError("Chế độ kiểm toán không hỗ trợ trong M3.")
        flags = [{"after": triple} for triple in masked_ordinary(graph, self.base)]
        witnesses = rule_witnesses(graph, self.base.identities, flags)
        public_counts = {}
        assessed = graph
        if exposure != "none":
            assessed, _, sources = public_merge(graph, self.data[f"public_web/{exposure}.json"], self.base.identities,
                                                 self.data["evaluation/public_identity.json"],
                                                 self.data["public_web/entity_aliases.json"])
            known = {row["masked_key"] for row in witnesses}
            witnesses = rule_witnesses(assessed, self.base.identities, flags)
            public_counts = channel_counts(witnesses, sources, known)
        rows, candidates = score_graph(assessed, self.base.identities, self.seed, self.corpus)
        sensitive = set(self.plan["release"]["sensitive_relations"])
        counts = Counter(h for h, relation, _ in graph["triples"] if relation in sensitive)
        utility = release_utility(graph, self.base, self.plan)
        result = {"subjects": len(rows), "candidates": candidates, "violations": len(witnesses),
                  "violation_rate": len(witnesses) / len(rows), "methods": summarize_methods(rows, counts, curves=False),
                  "utility": utility, "gate": release_gate(graph, self.base, utility, len(witnesses), self.plan["policy"],
                                                           approved=approved), **public_counts}
        return (result, rows) if with_rows else result


def load_case(seed, variant, corpus):
    if corpus not in CORPORA:
        raise ValueError("Corpus M3 phải là 15 hoặc fix3.")
    manifest, files = read_dataset(destination_for(seed, variant))
    if files["plan.json"] != plan_path(variant).read_bytes():
        raise ValueError("Kế hoạch của bộ dữ liệu khác kế hoạch đã chốt.")
    data = {name: json.loads(value) for name, value in files.items()}
    plan = data["plan.json"]
    base = build_base(data["source.json"], plan, seed)
    return Case(manifest, data, plan, base, corpus, data[f"release/{corpus}.json"],
                data[f"evaluation/move_events/{corpus}.json"])


def _slim(cell):
    return {"violations": cell["violations"], "violation_rate": cell["violation_rate"],
            "methods": {name: {"rho": row["rho"], "hits": row["hits"],
                               "sensitive_facts_disclosed": row["sensitive_facts_disclosed"]}
                        for name, row in cell["methods"].items()},
            "utility": {key: cell["utility"][key] for key in ("retained_ordinary_fraction", "median_relative_error",
                                                               "unanswerable_query_count", "query_count")},
            "gate": cell["gate"]}


def rank_solutions(before, proposals, codes=GRAPH_SOLUTIONS):
    ranked = []
    for code in codes:
        after = proposals[code]
        gain = before["violation_rate"] - after["violation_rate"]
        delta = after["utility"]["retained_ordinary_fraction"] - before["utility"]["retained_ordinary_fraction"]
        loss = max(0.0, -delta)
        ranked.append({"solution": code, "violation_rate_reduction": gain, "retained_fraction_delta": delta,
                       "gain_per_loss": gain / loss if loss else None,
                       "max_method_rho_delta": max(after["methods"][name]["rho"] - before["methods"][name]["rho"]
                                                   for name in METHODS),
                       "eligible_for_greedy": gain > 0 and all(after["gate"]["checks"][key]
                                    for key in ("retained", "relative_error") if before["gate"]["checks"][key])})
    return sorted(ranked, key=lambda row: (not row["eligible_for_greedy"], row["gain_per_loss"] is not None,
                                           -(row["gain_per_loss"] or 0), -row["violation_rate_reduction"],
                                           -row["retained_fraction_delta"], row["max_method_rho_delta"], row["solution"]))


def greedy(case, exposure, before, candidates, results):
    current, observed, selected = case.release, before, []
    remaining = dict(candidates)
    codes = graph_solutions(case.base)
    while remaining:
        ranking = rank_solutions(observed, results, codes)
        option = next((row["solution"] for row in ranking if row["solution"] in remaining
                       and row["eligible_for_greedy"]), None)
        if option is None:
            return {"selected": selected, "stop": "no_eligible_improvement", "after": _slim(observed)}
        before_step = observed
        current, observed = remaining.pop(option), results[option]
        selected.append({"solution": option, "before_violations": before_step["violations"],
                         "after_violations": observed["violations"],
                         "retained_delta": observed["utility"]["retained_ordinary_fraction"] -
                                           before_step["utility"]["retained_ordinary_fraction"]})
        if all(value for key, value in observed["gate"]["checks"].items() if key != "approval"):
            return {"selected": selected, "stop": "technical_gate_met", "after": _slim(observed)}
        for code in remaining:
            remaining[code], _ = apply_solution(current, case.base, case.journal, code, case.plan["policy"])
            results[code] = case.evaluate(remaining[code], exposure)
        # rank_solutions always expects every option. Exhausted choices are inert.
        for code in codes:
            if code not in remaining:
                results[code] = observed
    return {"selected": selected, "stop": "no_options_left", "after": _slim(observed)}


def _suffix(seed, variant):
    return str(seed) if variant == STANDARD else f"{seed}_{variant}"


def _record_proposal(case, code, graph, detail, reviewed):
    metadata = {"seed": case.seed, "variant": case.manifest["variant"], "corpus": case.corpus, "solution": code,
                "plan_sha256": case.manifest["plan_sha256"], "parent_sha256": digest(case.release),
                "release_sha256": digest(graph), "state": "proposed"}
    proposal_id = digest(metadata)
    folder = PRIVATE / "proposals" / proposal_id
    write_json(folder / "proposal.json", {**metadata, "proposal_id": proposal_id, "detail": detail, "expected": reviewed})
    if code in graph_solutions(case.base):
        write_json(folder / "release.json", graph)
    return {**metadata, "proposal_id": proposal_id}


def run_mitigation(seed, variant=STANDARD, *, progress=None):
    suffix = _suffix(seed, variant)
    m2 = json.loads((REPORTS / f"two_key_grid_{suffix}.json").read_bytes())
    m2_high = json.loads((REPORTS / f"two_key_public_upper_{suffix}.json").read_bytes())
    results = {}
    for corpus in CORPORA:
        case = load_case(seed, variant, corpus)
        if m2["manifest_sha256"] != digest(case.manifest) or m2_high["manifest_sha256"] != digest(case.manifest):
            raise ValueError("Kết quả M2 khác bộ đầu vào M3.")
        graphs, changes = {}, {}
        codes = graph_solutions(case.base)
        for code in codes:
            graphs[code], changes[code] = apply_solution(case.release, case.base, case.journal, code, case.plan["policy"])
        reference = case.manifest["files"]["release/00.json"]["sha256"]
        if digest(graphs["A"]) != reference:
            raise ValueError("Sửa nhãn A không khôi phục bản 00 từng byte.")
        detail = {**changes, "G": schema_audit(case.release, case.base, case.journal),
                  "H": label_sample(case.release, case.base, case.journal, case.plan["policy"], seed, corpus)}
        tables, detail["K"] = aggregate_tables(case.base, case.data["source.json"], case.plan)
        write_json(PRIVATE / "tables" / suffix / f"{corpus}.json", tables)
        audit = {}
        for exposure in SCOPES:
            if progress:
                progress(corpus, exposure)
            before = case.evaluate(case.release, exposure)
            previous = m2["corpora"][corpus] if exposure == "none" else m2_high["corpora"][corpus][exposure]
            if before["violations"] != previous["violations"] or any(before["methods"][method]["hits"] !=
                    previous["methods"][method]["hits"] for method in METHODS):
                raise ValueError("Số trước giảm thiểu khác M2.")
            after = {code: case.evaluate(graph, exposure) if changes[code]["graph_changed"] else before
                     for code, graph in graphs.items()}
            ranking = rank_solutions(before, after, codes)
            choices = greedy(case, exposure, before, graphs, after.copy())
            audit[exposure] = {"before": before, "after": after, "ranking": ranking, "greedy": choices}
        high = audit["high"]["before"]
        detail["I"] = {exposure: audit[exposure]["before"]["gate"] for exposure in SCOPES}
        detail["J"] = {"scope": UPPER_BOUND, "recommendations": [
            {"channel": channel, "new_violations_contributed": count, "advice": CHANNEL_GUIDANCE[channel]}
            for channel, count in sorted(high["new_violations_by_channel"].items(), key=lambda row: (-row[1], row[0]))]}
        proposals = {}
        for code in solutions_for(case.base):
            measured = {exposure: audit[exposure]["after"].get(code, audit[exposure]["before"]) for exposure in SCOPES}
            metadata = _record_proposal(case, code, graphs.get(code, case.release), detail[code], measured)
            proposals[code] = {**metadata, "detail": detail[code], "after": measured}
        results[corpus] = {"same_bytes_as_00_after_A": True, "proposals": proposals,
                           "scopes": {exposure: {key: row[key] for key in ("before", "ranking", "greedy")}
                                      for exposure, row in audit.items()}}
    report = {"seed": seed, "variant": variant, "plan_sha256": case.manifest["plan_sha256"],
              "upper_bound_label": UPPER_BOUND, "corpora": results}
    output = REPORTS / f"two_key_m3_{suffix}.json"
    write_json(output, report)
    return {"seed": seed, "variant": variant, "proposals": len(CORPORA) * len(solutions_for(case.base)), "report": str(output)}


def approve_mitigation(proposal_id, *, simulate=False):
    if len(proposal_id) != 64 or any(ch not in "0123456789abcdef" for ch in proposal_id):
        raise ValueError("Mã đề xuất không hợp lệ.")
    folder = PRIVATE / "proposals" / proposal_id
    metadata = json.loads((folder / "proposal.json").read_bytes())
    if metadata["proposal_id"] != proposal_id or metadata["solution"] not in (*GRAPH_SOLUTIONS, *INVERSE_SOLUTIONS):
        raise ValueError("Cần mã đề xuất thay đổi đồ thị A–E, L hoặc M.")
    case = load_case(metadata["seed"], metadata["variant"], metadata["corpus"])
    if metadata["solution"] not in graph_solutions(case.base):
        raise ValueError("Giải pháp L và M chỉ dùng cho bản xuất hai chiều.")
    graph = json.loads((folder / "release.json").read_bytes())
    if (metadata["plan_sha256"] != case.manifest["plan_sha256"] or metadata["parent_sha256"] != digest(case.release)
            or metadata["release_sha256"] != digest(graph)):
        raise ValueError("Dữ liệu thay đổi kể từ khi đề xuất.")
    audited = {exposure: case.evaluate(graph, exposure, approved=True) for exposure in SCOPES}
    for exposure, outcome in audited.items():
        expected = metadata["expected"][exposure]
        if (outcome["methods"], outcome["violations"], outcome["utility"]) != (
                expected["methods"], expected["violations"], expected["utility"]):
            raise ValueError("Kiểm toán lại không tái lập kết quả lúc đề xuất.")
    review = {"seed": case.seed, "variant": case.manifest["variant"], "corpus": case.corpus,
              "solution": metadata["solution"], "proposal_id": proposal_id,
              "approval_role": "steward_simulation" if simulate else "steward",
              "state": "simulation_approved_and_reaudited" if simulate else "approved_and_reaudited",
              "release_sha256": metadata["release_sha256"],
              "scopes": {key: {"gate_passed": value["gate"]["passed"], "metrics": _slim(value)}
                         for key, value in audited.items()}}
    destination = PRIVATE / "simulations" / proposal_id if simulate else folder
    suffix = "_simulation" if simulate else ""
    write_json(destination / "approval_and_reaudit.json", {**review, "audit": audited})
    write_json(REPORTS / f"two_key_m3_review_{proposal_id[:16]}{suffix}.json", review)
    return review

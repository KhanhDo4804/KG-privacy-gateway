"""Aggregate Phase M2 comparisons on the frozen corpora."""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import replace
from hashlib import sha256
import json
import math
from statistics import mean, median, stdev

from scipy.stats import binomtest

from company_rag.two_key_dataset import PLAN, STANDARD, apply_move, build_base, destination_for, move_pools, read_dataset
from company_rag.v3_dataset import json_bytes
from fb15k_demo.common import DEMO

from .experiment import write_json
from .two_key_experiment import METHODS, PRIVATE, REPORTS, UPPER_BOUND, score_graph, summarize_methods, wilson
from .two_key_policy import rule_witnesses


CORPORA = ("00", "05", "10", "15", "15_nested", "fix1", "fix2", "fix3")
PROPORTIONAL = ("05", "10", "15")
FIXED = ("fix1", "fix2", "fix3")
MODEL_METHOD = "resource_allocation"
LABELS = dict(zip(METHODS, ("CN", "Jaccard", "AA", "RA", "WA", "PPR", "Ngẫu nhiên", "Ngẫu nhiên 2 bước",
                            "Khớp quan hệ")))


def histogram_by_owner(events, subjects):
    counts = Counter(event["subject"] for event in events)
    return counts, dict(sorted(Counter(counts[subject] for subject in subjects).items()))


def nested_accounting(base, data, plan):
    pools = move_pools(base)
    events = {name: data[f"evaluation/move_events/{name}.json"] for name in ("10", "15_nested", "15")}
    inherited = {tuple(row["before"]): row["subject"] for row in events["10"]}
    incidence = {idx: inherited[triple] for idx, triple in enumerate(base.triples) if triple in inherited}
    credited, foreign, overshot_before_sampling, increments = Counter(), Counter(), 0, 0
    for subject, units in pools.items():
        eligible = [index for unit in units for index in unit]
        quota = round(len(eligible) * plan["move"]["corpora"]["15_nested"]["rate"])
        credited[subject] = sum(index in incidence for index in eligible)
        foreign[subject] = sum(index in incidence and incidence[index] != subject for index in eligible)
        overshot_before_sampling += max(0, credited[subject] - quota)
        increments += max(0, quota - credited[subject])
    nested = data["move_profiles/15_nested.json"]
    independent = data["move_profiles/15.json"]
    requested = nested["requested_edges"]
    added = nested["moved_edges"] - nested["inherited_edges"]
    collisions = nested["collision_edges"]
    cross = sum(foreign.values())
    if sum(credited.values()) != len(inherited) + cross or increments != requested - sum(credited.values()) + overshot_before_sampling:
        raise ValueError("Đối chiếu số cạnh kế thừa của 15_nested không khớp.")
    return {"histograms_by_owner": {name: histogram_by_owner(rows, pools)[1] for name, rows in events.items()},
            "requested_edges": requested, "inherited_unique_edges": len(inherited),
            "inherited_edges_credited_to_other_person": cross, "persons_credited_for_other_persons_edges": sum(value > 0 for value in foreign.values()),
            "inherited_incident_edge_credits": sum(credited.values()), "inherited_credits_above_quota": overshot_before_sampling,
            "remaining_quota": increments, "nested_extra_from_mirror_units": added + collisions - increments,
            "nested_collision_edges": collisions, "nested_added_edges": added, "nested_moved_edges": nested["moved_edges"],
            "independent_extra_from_mirror_units": independent["moved_edges"] + independent["collision_edges"] - requested,
            "independent_collision_edges": independent["collision_edges"], "independent_moved_edges": independent["moved_edges"]}


def _groups(as_rows, field):
    buckets = defaultdict(list)
    for row in as_rows:
        buckets[row[field]].append(row)
    return {key: _rate_table(values) for key, values in sorted(buckets.items())}


def _rate_table(rows):
    return {"subjects": len(rows), "methods": {
        method: {"hits": (hits := sum(row["methods"][method]["hit"] for row in rows)),
                 "rho": hits / len(rows) if rows else None, "wilson_95": wilson(hits, len(rows)),
                 "sensitive_facts_disclosed": sum(row["sensitive_facts"] for row in rows
                                                  if row["methods"][method]["hit"])} for method in METHODS}}


def _pairs(outcomes, left, right):
    first, second = outcomes[left], outcomes[right]
    summaries = {}
    for method in METHODS:
        a = sum(row[method]["hit"] and not second[key][method]["hit"] for key, row in first.items())
        b = sum(not row[method]["hit"] and second[key][method]["hit"] for key, row in first.items())
        summaries[method] = {"left_only": a, "right_only": b, "exact_mcnemar_p": binomtest(a, a + b).pvalue if a + b else 1.0}
    return summaries


def _regression(rows, predictors, *, conditional=False, clustered=False):
    import numpy as np
    import pandas as pd
    import statsmodels.api as sm
    from statsmodels.discrete.conditional_models import ConditionalLogit

    frame = pd.DataFrame(rows)
    y = frame["hit"].astype(float)
    if y.nunique() < 2:
        return {"status": "constant_outcome"}
    exog = frame[predictors]
    try:
        if conditional:
            keep = frame.groupby("subject")["hit"].transform("nunique") > 1
            frame, exog, y = frame[keep], exog[keep], y[keep]
            if frame.empty:
                return {"status": "no_discordant_subjects"}
            fit = ConditionalLogit(y, exog, groups=frame["subject"]).fit(disp=False, maxiter=200)
        else:
            model = sm.GLM(y, sm.add_constant(exog), family=sm.families.Binomial())
            fit = model.fit(cov_type="cluster", cov_kwds={"groups": frame["subject"]}) if clustered else model.fit()
        conf = fit.conf_int()
        estimates = {name: {"coefficient": float(fit.params[name]), "odds_ratio": math.exp(fit.params[name]),
                            "ci95_odds_ratio": [math.exp(value) for value in conf.loc[name]],
                            "p_value": float(fit.pvalues[name])} for name in predictors}
        if not np.isfinite([value for row in estimates.values()
                            for value in (row["coefficient"], row["p_value"], *row["ci95_odds_ratio"])]).all():
            return {"status": "nonfinite_fit"}
    except (ValueError, np.linalg.LinAlgError, OverflowError):
        return {"status": "fit_failed"}
    return {"status": "fit", "observations": len(frame), "subjects": frame["subject"].nunique(),
            "converged": bool(getattr(fit, "converged", True)), "terms": estimates}


def _simulate(base, seed, plan, corpora):
    pools, moved = move_pools(base), {}
    for corpus in corpora:
        options = plan["move"]["corpora"][corpus]
        graph, events, stats, moved[corpus] = apply_move(base, pools, seed, corpus, options,
                                                        moved.get(options.get("inherits")))
        yield corpus, graph, events, stats


def _without_salary(base, seed, plan, outcomes):
    medical_relations = set(plan["release"]["sensitive_relations"]) - {"salary_band"}
    subjects = {h for h, relation, _ in base.triples if relation in medical_relations}
    sensitive = Counter(h for h, relation, _ in base.triples if relation in medical_relations)
    full_counts = Counter(h for h, relation, _ in base.triples if relation in plan["release"]["sensitive_relations"])
    facts = [fact for fact in base.triples if fact[1] != "salary_band"]
    eligible = [row for row in base.identities if row["masked_key"] in subjects]
    nodes = [node for node in base.nodes if node["type"] != "salary_band"
             and (node["key_role"] != "masked" or node["id"] in subjects)]
    variant = replace(base, nodes=nodes, triples=facts, identities=eligible)
    summary = {}
    for name, graph, events, stats in _simulate(variant, seed, plan, ("00", "15")):
        scored, candidates = score_graph(graph, eligible, seed, name)
        summary[name] = {"subjects": len(subjects), "candidates": candidates, "realized_move_edges": stats["moved_edges"],
                         "violations": len(rule_witnesses(graph, eligible, events)),
                         "without_salary": summarize_methods(scored, sensitive, curves=False),
                         "same_subjects_with_salary": summarize_methods(
                             {key: row for key, row in outcomes[name].items() if key in subjects}, full_counts, curves=False)}
    return summary


def _without_multi_relations(base, seed, plan, corpora):
    omitted = set(plan["release"]["derived_ordinary_relations"]) | {plan["release"]["collaboration"]["relation"]}
    variant = replace(base, triples=[fact for fact in base.triples if fact[1] not in omitted],
                      ordinary_relations=base.ordinary_relations - omitted)
    return {name: {"moved_edges": stats["moved_edges"], "violations": len(rule_witnesses(graph, base.identities, events))}
            for name, graph, events, stats in _simulate(variant, seed, plan, corpora)}


def analyze_seed(seed, variant, plan):
    manifest, files = read_dataset(destination_for(seed, variant))
    data = {name: json.loads(value) for name, value in files.items()}
    suffix = str(seed) if variant == STANDARD else f"{seed}_{variant}"
    outcome_bundle = json.loads((PRIVATE / suffix / "outcomes.json").read_bytes())
    if (outcome_bundle["plan_sha256"] != manifest["plan_sha256"]
            or outcome_bundle["manifest_sha256"] != sha256(json_bytes(manifest)).hexdigest()):
        raise ValueError("Chỉ phân tích kết quả của kế hoạch đã chốt.")
    outcomes = outcome_bundle["corpora"]
    base = build_base(data["source.json"], plan, seed)
    pools = move_pools(base)
    degrees = {key: sum(map(len, units)) for key, units in pools.items()}
    degree_mid = median(degrees.values())
    counts = Counter(h for h, relation, _ in base.triples if relation in plan["release"]["sensitive_relations"])
    corpus_orders = [name for name in CORPORA if name in outcomes]
    strata, records = {}, []
    for corpus in corpus_orders:
        events = data[f"evaluation/move_events/{corpus}.json"]
        by_owner, _ = histogram_by_owner(events, pools)
        owner_relations = defaultdict(set)
        for event in events:
            owner_relations[event["subject"]].add(event["before"][1])
        rows = [{"subject": f"{seed}:{key}", "move_count": by_owner[key], "degree": degrees[key],
                 "degree_bucket": "le_median" if degrees[key] <= degree_mid else "gt_median",
                 "degree_log2": math.log2(max(1, degrees[key])), "sensitive_facts": counts[key],
                 "methods": outcome, "hit": outcome[MODEL_METHOD]["hit"], "corpus": corpus}
                for key, outcome in outcomes[corpus].items()]
        per_relation = defaultdict(list)
        for key, row in zip(outcomes[corpus], rows):
            for relation in owner_relations[key]:
                per_relation[relation].append(row)
        strata[corpus] = {"by_realized_move": _groups(rows, "move_count"), "by_ordinary_degree": _groups(rows, "degree_bucket"),
                          "by_move_and_degree": _groups([{**row, "stratum": f'{row["move_count"]}:{row["degree_bucket"]}'}
                                                         for row in rows], "stratum"),
                          "by_moved_relation": {rel: _rate_table(bucket) for rel, bucket in sorted(per_relation.items())}}
        if corpus in FIXED:
            exact = int(corpus[-1])
            strata[corpus]["exactly_requested_k"] = _rate_table([row for row in rows if row["move_count"] == exact])
        records.extend(rows)
    nesting = nested_accounting(base, data, plan) if "15_nested" in outcomes else None
    if nesting is not None:
        nesting["paired_comparisons"] = {f"{left}_vs_{right}": _pairs(outcomes, left, right)
                                          for left, right in (("10", "15_nested"), ("10", "15"), ("15_nested", "15"))}
    return {"degree_bucket_cutoff": degree_mid, "strata": strata, "nested": nesting,
            "without_salary_band": _without_salary(base, seed, plan, outcomes),
            "without_multi_relations": _without_multi_relations(base, seed, plan, corpus_orders)}, records


def read_outputs(seeds, variant=STANDARD, *, upper=False):
    prefix = "two_key_public_upper" if upper else "two_key_grid"
    expected_hash = sha256(PLAN.read_bytes()).hexdigest()
    results = {}
    for seed in seeds:
        suffix = str(seed) if variant == STANDARD else f"{seed}_{variant}"
        report = json.loads((REPORTS / f"{prefix}_{suffix}.json").read_bytes())
        manifest = destination_for(seed, variant) / "manifest.json"
        if (report["plan_sha256"] != expected_hash or report["variant"] != variant or report["seed"] != seed
                or report["manifest_sha256"] != sha256(manifest.read_bytes()).hexdigest()):
            raise ValueError("Kết quả cũ không khớp kế hoạch chấm hiện tại.")
        results[seed] = report["corpora"]
    return results


def comparisons(main, plan):
    average = {}
    for corpus in CORPORA:
        cells = [rows[corpus] for rows in main.values()]
        values = {name: [cell["methods"][name]["rho"] for cell in cells] for name in METHODS}
        values["violation_rate"] = [cell["violation_rate"] for cell in cells]
        average[corpus] = {name: {"mean": mean(series), "sample_sd": stdev(series)} for name, series in values.items()}
    fb15k = {}
    for corpus, pin in plan["reference_inputs"]["fb15k_summary_sha256"].items():
        raw = (DEMO / "corpora" / corpus / "summary.json").read_bytes()
        if sha256(raw).hexdigest() != pin:
            raise ValueError("Hash số đo FB15k không khớp Phase 0.")
        original = json.loads(raw)
        fb15k[corpus] = {"subjects": original["subjects"], "methods": original["methods"]}
    return average, fb15k


def _format_rate(rate):
    return f"{rate * 100:.2f}".replace(".", ",")


def _rate_ci(result):
    lo, hi = result["wilson_95"]
    return f'{_format_rate(result["rho"])} [{_format_rate(lo)}; {_format_rate(hi)}]'


def write_tables(main, upper, size, size_upper, average, fb15k):
    standard_header = ["Seed", "Vi phạm", *LABELS.values()]
    lines = ["# Kết quả chi tiết M2", "", "Tỷ lệ tính theo %. Mỗi ô theo seed ghi ρ và khoảng Wilson 95%.",
             "Dòng cuối dùng trung bình và độ lệch chuẩn mẫu của năm seed.", "", "## Công ty giả lập 600 người · Chỉ bản phát hành"]

    def table(headers, rows):
        lines.extend(["", "| " + " | ".join(headers) + " |", "| " + " | ".join(["---", *(["---:"] * (len(headers) - 1))]) + " |"])
        lines.extend("| " + " | ".join(map(str, row)) + " |" for row in rows)

    def cell_row(key, cell):
        violation = {"rho": cell["violation_rate"], "wilson_95": wilson(cell["violations"], cell["subjects"])}
        return [key, _rate_ci(violation), *(_rate_ci(cell["methods"][method]) for method in METHODS)]

    for corpus in CORPORA:
        lines.extend(["", f"### `{corpus}`"])
        rows = [cell_row(seed, corp[corpus]) for seed, corp in main.items()]
        stats = average[corpus]
        rows.append(["Trung bình ± ĐLC", *(f'{_format_rate(stats[name]["mean"])} ± {_format_rate(stats[name]["sample_sd"])}'
                                           for name in ("violation_rate", *METHODS))])
        table(standard_header, rows)

    lines.extend(["", "## Công ty giả lập 2.000 người · Chỉ bản phát hành · seed 4242"])
    table(["Corpus", *standard_header[1:]], (cell_row(f"`{key}`", size[4242][key]) for key in ("00", "15", "fix3")))

    for title, collection in (("600 người", upper), ("2.000 người", size_upper)):
        lines.extend(["", f"## Công ty giả lập {title} · {UPPER_BOUND}"])
        for seed, corpora in collection.items():
            lines.extend(["", f"### Seed {seed} · {UPPER_BOUND}"])
            table(["Corpus / e", *standard_header[1:]],
                  (cell_row(f"`{corpus}` / {level}", cell) for corpus in CORPORA if corpus in corpora
                   for level, cell in sorted(corpora[corpus].items())))

    lines.extend(["", "## Đối chiếu FB15k-237 · Không so trực tiếp được", "",
                  "FB15k dùng tập đối tượng, phân bố quan hệ và mã định danh của bản tái lập bài báo. Tỷ lệ trong bảng tính theo %."])
    table(["Corpus", "Đối tượng", *LABELS.values()],
          ([f"`{corpus}`", row["subjects"], *(_rate_ci({"rho": row["methods"][method]["rho"],
               "wilson_95": wilson(row["methods"][method]["hits"], row["subjects"])}) for method in METHODS)]
           for corpus, row in fb15k.items()))
    (REPORTS / "two_key_m2_tables.md").write_bytes(("\n".join(lines) + "\n").encode())


def run_analysis():
    plan = json.loads(PLAN.read_bytes())
    seeds = [plan["default_seed"], *plan["sensitivity_seeds"]]
    main, upper = read_outputs(seeds), read_outputs(seeds, upper=True)
    size, size_upper = read_outputs([4242], "size_2000"), read_outputs([4242], "size_2000", upper=True)
    analysis, rows = {}, []
    for seed in seeds:
        analysis[seed], records = analyze_seed(seed, STANDARD, plan)
        rows.extend(records)
    size_analysis, _ = analyze_seed(4242, "size_2000", plan)
    average, fb15k = comparisons(main, plan)
    proportional = [row for row in rows if row["corpus"] in PROPORTIONAL]
    regression = {"method": MODEL_METHOD,
                  "move_and_degree": _regression(proportional, ["move_count", "degree_log2"], clustered=True),
                  "within_subject_move": _regression(proportional, ["move_count"], conditional=True),
                  "fixed_degree": {corpus: _regression([row for row in rows if row["corpus"] == corpus], ["degree_log2"])
                                   for corpus in FIXED}}
    write_json(REPORTS / "two_key_m2_analysis.json", {
        "plan_sha256": sha256(PLAN.read_bytes()).hexdigest(), "seeds": seeds,
        "standard": analysis, "size_2000": size_analysis, "sample_mean_sd": average,
        "regression": regression, "fb15k": fb15k,
        "zero_leak": {seed: {"violations": all_cells["00"]["violations"], "methods": {
            method: {key: value for key, value in all_cells["00"]["methods"][method].items() if key in {"hits", "answered"}}
            for method in METHODS}} for seed, all_cells in main.items()}})
    write_tables(main, upper, size, size_upper, average, fb15k)
    return {"standard_seeds": seeds, "score_cells": sum(map(len, main.values())) + len(size[4242]),
            "analysis": "reports/v3/two_key_m2_analysis.json", "tables": "reports/v3/two_key_m2_tables.md"}

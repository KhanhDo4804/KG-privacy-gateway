"""Two-step Fix ladder for the fully masked release (Gateway "Che hết"), scored against the gate fixed beforehand.

The release is the L2 employee census of the v3.1 data that `deal.py` audits: every employee is only an `ANO_`
key. The ladder reuses existing code and adds no threshold:

1. generalize: `full_mask_auditoring.generalize` (skill -> skill group, team -> department, commune -> province,
   joined and graduation year -> 3-year range). Fields the release does not carry are left as they are.
2. on the generalized release, drop ordinary edges to a value that only 1-2 `PUB_` profiles of the main public KG
   (exposure "mid") link to. A value no public profile has cannot join anyone, so it is kept.

Each release is scored with `deal.Evaluator` (the paper's rule, nine methods, two-hop random control expectation
and nine due-diligence queries) at every attacker exposure. The ladder stops at the first step whose release
passes the technical gate at the main exposure. Runs in the trusted zone (scoring needs the answer key); the report
holds aggregates only.

    python -m risk_engine.full_mask_ladder --seed 4242 --seed 7
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path

from company_rag.v3_dataset import DEFAULT_OUTPUT, REGULAR_RELATIONS, ROOT, json_bytes, load_dataset
from fb15k_demo.baselines import STRUCTURAL

from .deal import ATTACK_EXPOSURES, LEVEL, MAIN_EXPOSURE, Evaluator, due_diligence_queries
from .experiment import write_json
from .full_mask_auditoring import _apply, generalize

VERSION = 1
RARE_MIN, RARE_MAX = 1, 2
# Percent gate for the fully masked release, set on 12/12/2026 after the ladder results were seen (phase_FM.md).
# 0.09: risk threshold of EMA Policy 0070 / Health Canada PRCI for public clinical data, used as a reference only.
PERCENT_THRESHOLD = 0.09
PERCENT_GATE = "full_mask_gate_percent.json"
STEPS = ("original", "generalize", "rare_values")
REPORTS = ROOT / "reports" / "v3"
RELEASES = ROOT / "data" / "public" / "company_deal"


def public_profile_counts(public: dict) -> dict[str, int]:
    """Value node -> number of distinct `PUB_` profiles linked to it by one edge, either direction."""
    profiles = defaultdict(set)
    for head, _, tail in public["triples"]:
        if head.startswith("PUB_") and not tail.startswith("PUB_"):
            profiles[tail].add(head)
        elif tail.startswith("PUB_") and not head.startswith("PUB_"):
            profiles[head].add(tail)
    return {value: len(people) for value, people in profiles.items()}


def drop_rare_values(release: dict, public: dict, ordinary=REGULAR_RELATIONS) -> tuple[dict, list[tuple]]:
    """Remove ordinary edges from an `ANO_` key to a value that only 1-2 public profiles link to."""
    roles = {node["id"]: node["key_role"] for node in release["nodes"]}
    counts = public_profile_counts(public)
    changes = [((head, relation, tail), None) for head, relation, tail in sorted(map(tuple, release["triples"]))
               if roles.get(head) == "masked" and relation in ordinary and roles.get(tail) == "value"
               and RARE_MIN <= counts.get(tail, 0) <= RARE_MAX]
    return _apply(release, changes), changes


def ordinary_edges(release: dict) -> int:
    roles = {node["id"]: node["key_role"] for node in release["nodes"]}
    return sum(1 for head, relation, _ in map(tuple, release["triples"])
               if roles.get(head) == "masked" and relation in REGULAR_RELATIONS)


def digest(data) -> str:
    return sha256(json_bytes(data)).hexdigest()


def cell(summary: dict) -> dict:
    """What the report keeps of one scored release: counts only."""
    strongest = summary["strongest"]
    method = summary["methods"][strongest]
    statuses = [row["status"] for row in summary["utility"]["queries"]]
    return {
        "subjects": summary["subjects"], "candidates": summary["candidates"], "violations": summary["violations"],
        "strongest": strongest, "hits": method["hits"], "rho": method["rho"], "wilson_95": method["wilson_95"],
        "control_expected": summary["control_expected"], "excess": summary["excess"],
        "queries": {"exact": statuses.count("exact"), "coarse": statuses.count("coarse"), "lost": statuses.count("lost")},
        "query_rows": summary["utility"]["queries"],
        "median_relative_error": summary["utility"]["median_relative_error"],
        "exact_ordinary_facts": summary["utility"]["exact_ordinary_facts"],
        "scope_ordinary_facts": summary["utility"]["ordinary_facts"],
        "retained_ordinary_fraction": summary["utility"]["retained_ordinary_fraction"],
        "sensitive_facts_disclosed": max(summary["methods"][name]["sensitive_facts_disclosed"] for name in STRUCTURAL),
        "methods": {name: {"hits": row["hits"], "rho": row["rho"], "wilson_95": row["wilson_95"]}
                    for name, row in summary["methods"].items()},
        "checks": summary["checks"], "technical_gate": summary["technical_gate"],
    }


def ladder(base: dict, public_main: dict) -> dict[str, tuple[dict, list[tuple]]]:
    """The releases of the ladder, each built on the previous one."""
    step1, changes1 = generalize(base)
    step2, changes2 = drop_rare_values(step1, public_main)
    return {"original": (base, []), "generalize": (step1, changes1), "rare_values": (step2, changes2)}


def stop_step(cells: dict) -> str | None:
    """The first step whose release passes the gate at the main exposure; None when no step does."""
    return next((step for step in STEPS if cells[step][MAIN_EXPOSURE]["technical_gate"]), None)


def percent_gate(cell: dict, threshold: float = PERCENT_THRESHOLD) -> dict:
    """Đạt when the Wilson 95% upper bound of the strongest structural method's top-1 rate is at most the threshold
    and no due-diligence query is lost. The threshold may only be stricter than the 9% reference."""
    if not 0 < threshold <= PERCENT_THRESHOLD:
        raise ValueError("Ngưỡng cổng che hết phải lớn hơn 0 và không vượt 9%.")
    upper = cell["wilson_95"][1]
    lost = cell["queries"]["lost"]
    checks = {"wilson_upper": upper <= threshold, "queries": lost == 0}
    return {"wilson_upper": upper, "threshold": threshold, "lost": lost, "checks": checks, "passed": all(checks.values())}


def regate(report: dict, threshold: float = PERCENT_THRESHOLD) -> dict:
    """Apply the percent gate to an existing ladder report, without scoring again. The old gate stays as reference."""
    cells = {}
    for step in STEPS:
        cells[step] = {}
        for exposure in ATTACK_EXPOSURES:
            cell = report["cells"][step][exposure]
            cells[step][exposure] = {
                "strongest": cell["strongest"], "hits": cell["hits"], "subjects": cell["subjects"], "rho": cell["rho"],
                "wilson_95": cell["wilson_95"], "queries": cell["queries"],
                "retained_ordinary_fraction": cell["retained_ordinary_fraction"],
                "percent_gate": percent_gate(cell, threshold),
                "reference_random_2hop": {"control_expected": cell["control_expected"], "passed": cell["technical_gate"]},
            }
    stop = next((step for step in STEPS if cells[step][MAIN_EXPOSURE]["percent_gate"]["passed"]), None)
    return {"seed": report["seed"], "ladder_sha256": digest(report), "threshold": threshold,
            "main_exposure": report["main_exposure"], "cells": cells,
            "stop": stop, "result": "pass" if stop is not None else "fail",
            "reference_random_2hop": {"stop": report["stop"], "result": report["result"]}}


def run(seed: int, *, folder: Path | None = None, releases: Path | None = None, progress=print) -> dict:
    manifest, data = load_dataset(folder or DEFAULT_OUTPUT / str(seed))
    if manifest["seed"] != seed:
        raise ValueError("Seed không khớp manifest.")
    evaluate = Evaluator(data, seed)
    base = data[f"release/{LEVEL}.json"]
    built = ladder(base, data[f"public_web/{MAIN_EXPOSURE}.json"])
    cells, steps = {}, {}
    for step, (release, changes) in built.items():
        cells[step] = {exposure: cell(evaluate(release, exposure, f"{LEVEL}:ladder:{step}")) for exposure in ATTACK_EXPOSURES}
        main = cells[step][MAIN_EXPOSURE]
        progress(f"seed {seed} · {step} · {MAIN_EXPOSURE}: {main['strongest']} {main['hits']}/{main['subjects']}"
                 f" · kỳ vọng {main['control_expected']:.1f} · truy vấn {main['queries']} · cổng {main['technical_gate']}")
        by_relation = defaultdict(int)
        for before, _ in changes:
            by_relation[before[1]] += 1
        steps[step] = {"release_sha256": digest(release), "triples": len(release["triples"]),
                       "ordinary_edges": ordinary_edges(release), "changed": len(changes),
                       "removed": sum(after is None for _, after in changes),
                       "by_relation": dict(sorted(by_relation.items(), key=lambda item: (-item[1], item[0])))}
        if step != "original":
            write_json((releases or RELEASES) / str(seed) / f"fix_{step}.json", release)
    stop = stop_step(cells)
    return {
        "version": VERSION, "seed": seed, "level": LEVEL, "rule": "one_intermediate_node",
        "plan_sha256": manifest["plan_sha256"], "main_exposure": MAIN_EXPOSURE,
        "rare_profiles": [RARE_MIN, RARE_MAX],
        "queries": [query["id"] for query in due_diligence_queries(data["plan.json"])],
        "files": {"release": manifest["files"][f"release/{LEVEL}.json"]["sha256"],
                  "public_web": {exposure: manifest["files"][f"public_web/{exposure}.json"]["sha256"]
                                 for exposure in ATTACK_EXPOSURES}},
        "steps": steps, "cells": cells,
        "stop": stop, "result": "pass" if stop is not None else "fail",
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Thang Fix hai bước cho bản che hết (vùng tin cậy)")
    parser.add_argument("--seed", type=int, action="append", required=True)
    parser.add_argument("--out", type=Path, default=REPORTS)
    parser.add_argument("--regate", action="store_true",
                        help="Chỉ xét lại cổng theo %% trên báo cáo đã có trong --out, không chấm lại")
    parser.add_argument("--threshold", type=float, default=PERCENT_THRESHOLD)
    args = parser.parse_args(argv)
    if args.regate:
        result = {"version": VERSION, "decided": "2026-12-12", "threshold": args.threshold, "seeds": {}}
        for seed in args.seed:
            report = json.loads((args.out / f"full_mask_ladder_{seed}.json").read_text(encoding="utf-8"))
            result["seeds"][str(seed)] = regate(report, args.threshold)
            print(json.dumps({"seed": seed, "stop": result["seeds"][str(seed)]["stop"],
                              "result": result["seeds"][str(seed)]["result"]}, ensure_ascii=False))
        write_json(args.out / PERCENT_GATE, result)
        return 0
    for seed in args.seed:
        report = run(seed)
        write_json(args.out / f"full_mask_ladder_{seed}.json", report)
        print(json.dumps({"seed": seed, "stop": report["stop"], "result": report["result"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

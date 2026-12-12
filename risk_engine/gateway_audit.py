"""Gateway audit of uploaded files: policy check, audit, Fix and the fixed draft (trusted zone).

The employee portal sends the four files of `export_gateway` (docs/GATEWAY_APP.md, mục 4). This module reuses the
same reader, scorers, gates and Fix as the research code; it changes no scoring, threshold or ladder.

- `nhay_cam`: release-only audit of the two-key draft (`Case.evaluate`, gate `release_gate` of the plan; the
  steward's approval is outside the gate, docs mục 6). Fix: ordinary facts on `ANO_` keys go back to the named key
  (`export_gateway.relabel`).
- `che_het`: `deal.Evaluator` against the admin's public KG at the configured seed and exposure; percent gate
  (`full_mask_ladder.percent_gate`). Fix: the ladder, step 1 then step 2 only when step 1 fails, at that exposure.

What a result holds is limited to aggregates and the `ANO_` keys the strongest structural method links correctly.
It never holds employee codes, public profiles, mapping rows, original facts or violation paths.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
import sys
import time

from company_rag.two_key_dataset import BaseRelease, plan_path
from company_rag.v3_dataset import ROOT, json_bytes
from fb15k_demo.baselines import METHODS, STRUCTURAL

from .deal import Evaluator, LEVEL
from .export_gateway import (
    ORDINARY, SENSITIVE, TWO_KEY, GatewayInputs, admin_side, bundle, parse_inputs, parse_relations, relabel, tsv_bytes,
)
from .full_mask_auditoring import generalize
from .full_mask_ladder import PERCENT_THRESHOLD, cell, drop_rare_values, percent_gate
from .two_key_mitigation import Case

POLICY_COLUMNS = ("loai", "nguoi_ngoai_biet", "kieu_dau", "kieu_duoi", "chieu_xuoi")
EXPOSURES = ("low", "mid", "high")


@dataclass(frozen=True)
class Settings:
    """Server-side choices the client cannot send: public KG, two-key plan and the random-control labels."""
    seed: int = 4242
    exposure: str = "mid"
    two_key: str = "v3_3"
    corpus_label: str = "15"
    threshold: float = PERCENT_THRESHOLD

    def __post_init__(self):
        if self.exposure not in EXPOSURES or self.two_key not in TWO_KEY:
            raise ValueError("Cấu hình Gateway sai mức KG công khai hoặc phiên bản hai khóa.")
        if not (isinstance(self.threshold, (int, float)) and 0 < self.threshold <= PERCENT_THRESHOLD):
            raise ValueError("Ngưỡng bản che hết phải lớn hơn 0 và không vượt 9%.")


class PolicyMismatch(ValueError):
    """The uploaded `quan_he.csv` differs from the approved policy; `differences` names each relation and column."""

    def __init__(self, differences: list[dict]):
        names = sorted({row["quan_he"] for row in differences})
        shown = ", ".join(names[:8]) + (f" và {len(names) - 8} quan hệ khác" if len(names) > 8 else "")
        super().__init__(f"quan_he.csv khác chính sách đã duyệt ở {len(names)} quan hệ: {shown}.")
        self.differences = differences


def policy_differences(uploaded: dict[str, dict], approved: dict[str, dict]) -> list[dict]:
    rows = []
    for name in sorted(uploaded.keys() | approved.keys()):
        if name not in approved:
            rows.append({"quan_he": name, "cot": "quan_he", "da_duyet": "(không có)", "tai_len": "có"})
        elif name not in uploaded:
            rows.append({"quan_he": name, "cot": "quan_he", "da_duyet": "có", "tai_len": "(không có)"})
        else:
            rows.extend({"quan_he": name, "cot": column, "da_duyet": approved[name][column], "tai_len": uploaded[name][column]}
                        for column in POLICY_COLUMNS if approved[name][column] != uploaded[name][column])
    return rows


def read_upload(files: dict[str, bytes], kind: str, approved: bytes, settings: Settings) -> GatewayInputs:
    """Check the upload against the approved relation policy, then parse it. Raises ValueError / PolicyMismatch."""
    differences = policy_differences(parse_relations(files["quan_he.csv"]), parse_relations(approved))
    if differences:
        raise PolicyMismatch(differences)
    return parse_inputs(files, kind, seed=settings.seed, corpus=settings.corpus_label, two_key=settings.two_key)


def _labels(inputs: GatewayInputs, label: str) -> set[str]:
    return {name for name, row in inputs.relations.items() if row["loai"] == label}


def _pct(value: float) -> str:
    return f"{value * 100:.1f}".replace(".", ",") + "%"


def _methods(rows: dict) -> dict:
    """Aggregates of the nine methods, kept for the admin portal (the employee response leaves them out)."""
    return {name: {key: rows[name].get(key) for key in ("hits", "answered", "rho", "wilson_95", "mrr")}
            for name in METHODS}


# Two-key draft --------------------------------------------------------------------------------------------------

def two_key_case(inputs: GatewayInputs) -> Case:
    plan = json.loads(plan_path(TWO_KEY[inputs.two_key][0]).read_bytes())
    sensitive = _labels(inputs, SENSITIVE)
    masked_of = {code: key for key, code in inputs.mapping.items()}
    unknown = {head for head, relation, _ in inputs.original if relation in sensitive and head not in masked_of}
    if unknown:
        raise ValueError("kg_goc.tsv có fact nhạy cảm của người không có trong anh_xa.tsv.")
    identities = [{"employee_id": code, "identified_key": code, "masked_key": key}
                  for key, code in sorted(inputs.mapping.items())]
    triples = sorted({(masked_of[head] if relation in sensitive else head, relation, tail)
                      for head, relation, tail in inputs.original})
    base = BaseRelease([], triples, identities, {}, _labels(inputs, ORDINARY), inputs.inverses)
    return Case({"seed": inputs.seed}, {}, plan, base, inputs.corpus, inputs.release, [])


def two_key_result(case: Case, graph: dict) -> dict:
    scored, rows = case.evaluate(graph, "none", with_rows=True)
    methods = scored["methods"]
    strongest = max(STRUCTURAL, key=lambda name: (methods[name]["hits"], -STRUCTURAL.index(name)))
    gate = scored["gate"]
    limits = case.plan["policy"]["release_gate"]
    checks = {key: value for key, value in gate["checks"].items() if key != "approval"}
    utility = scored["utility"]
    error = utility["median_relative_error"]
    reasons = []
    if not checks["strict"]:
        reasons.append(f"Còn {scored['violations']} vi phạm luật một node trung gian (phải là {limits['max_strict_violations']}).")
    if not checks["schema"]:
        reasons.append(f"Còn {gate['schema_flags']} cờ kiểm tra schema G: quan hệ thường nằm trên mã ANO_ "
                       f"(phải là {limits['max_schema_flags']}).")
    if not checks["retained"]:
        reasons.append(f"Chỉ giữ {_pct(utility['retained_ordinary_fraction'])} fact thường "
                       f"(cần ít nhất {_pct(limits['minimum_retained_ordinary_fraction'])}).")
    if not checks["relative_error"]:
        reasons.append("Không tính được sai số truy vấn." if error is None else
                       f"Sai số trung vị của truy vấn là {_pct(error)} (tối đa {_pct(limits['max_median_relative_error'])}).")
    exposed = sorted(target for target, row in rows.items() if row[strongest]["hit"])
    return {
        "passed": all(checks.values()), "reasons": reasons,
        "metrics": {"violations": scored["violations"], "schema_flags": gate["schema_flags"],
                    "strongest": strongest, "hits": methods[strongest]["hits"], "subjects": scored["subjects"],
                    "rate": methods[strongest]["rho"], "wilson_95": methods[strongest]["wilson_95"],
                    "retained_ordinary_fraction": utility["retained_ordinary_fraction"],
                    "median_relative_error": error, "checks": checks},
        "exposed": exposed, "methods": _methods(methods),
    }


# Fully masked draft ---------------------------------------------------------------------------------------------

@lru_cache(maxsize=4)
def _admin_side(seed: int) -> dict:
    return admin_side(seed)


def full_evaluator(inputs: GatewayInputs) -> Evaluator:
    identities = [{"employee_id": code, "masked_key": key} for key, code in sorted(inputs.mapping.items())]
    facts = ({fact for fact in inputs.original if fact[1] in _labels(inputs, ORDINARY)},
             {fact for fact in inputs.original if fact[1] in _labels(inputs, SENSITIVE)})
    return Evaluator(_admin_side(inputs.seed), inputs.seed, identities=identities, facts=facts)


def full_result(evaluate: Evaluator, release: dict, settings: Settings, step: str) -> dict:
    summary, exposed = evaluate(release, settings.exposure, f"{LEVEL}:ladder:{step}", exposed=True)
    scored = cell(summary)
    gate = percent_gate(scored, settings.threshold)
    reasons = []
    if not gate["checks"]["wilson_upper"]:
        reasons.append(f"Cận trên khoảng tin cậy 95% của tỉ lệ đoán đúng là {_pct(gate['wilson_upper'])}, "
                       f"vượt ngưỡng {_pct(settings.threshold)}.")
    if not gate["checks"]["queries"]:
        reasons.append(f"{gate['lost']} truy vấn nghiệp vụ bị mất.")
    return {
        "passed": gate["passed"], "reasons": reasons,
        "metrics": {"strongest": scored["strongest"], "hits": scored["hits"], "subjects": scored["subjects"],
                    "rate": scored["rho"], "wilson_95": scored["wilson_95"], "threshold": settings.threshold,
                    "exposure": settings.exposure, "queries": scored["queries"],
                    "retained_ordinary_fraction": scored["retained_ordinary_fraction"]},
        "exposed": exposed, "methods": _methods(summary["methods"]),
        "reference_random_2hop": {"control_expected": summary["control_expected"],
                                  "passed": summary["checks"]["exploitation"]},
    }


# Entry points ---------------------------------------------------------------------------------------------------

def _timed(work, *args):
    start = time.perf_counter()
    result = work(*args)
    return result, round(time.perf_counter() - start, 3)


def audit(inputs: GatewayInputs, settings: Settings) -> dict:
    """Score the uploaded draft as it is."""
    if inputs.kind == "nhay_cam":
        result, seconds = _timed(lambda: two_key_result(two_key_case(inputs), inputs.release))
    else:
        result, seconds = _timed(lambda: full_result(full_evaluator(inputs), inputs.release, settings, "original"))
    return {"kind": inputs.kind, "stage": "audit", **result, "seconds": seconds}


def fix(inputs: GatewayInputs, settings: Settings) -> tuple[dict, dict]:
    """Run the Fix for the kind; return the result after Fix and the fixed draft (kept server-side)."""
    start = time.perf_counter()
    steps = []
    if inputs.kind == "nhay_cam":
        case = two_key_case(inputs)
        ordinary = _labels(inputs, ORDINARY)
        fixed = relabel(inputs.release, inputs.mapping, ordinary)
        moved = sum(1 for head, relation, tail in inputs.release["triples"]
                    if relation in ordinary and (head in inputs.mapping or tail in inputs.mapping))
        result = two_key_result(case, fixed)
        steps.append({"step": "relabel", "label": "Chuyển fact thường về node có tên", "changed": moved,
                      "passed": result["passed"], "metrics": result["metrics"]})
    else:
        evaluate = full_evaluator(inputs)
        fixed, changes = generalize(inputs.release)
        result = full_result(evaluate, fixed, settings, "generalize")
        steps.append({"step": "generalize", "label": "Bước 1 · Tổng quát hóa", "changed": len(changes),
                      "passed": result["passed"], "metrics": result["metrics"]})
        if not result["passed"]:
            public = _admin_side(inputs.seed)[f"public_web/{settings.exposure}.json"]
            fixed, changes = drop_rare_values(fixed, public)
            result = full_result(evaluate, fixed, settings, "rare_values")
            steps.append({"step": "rare_values", "label": "Bước 2 · Lược bỏ giá trị hiếm", "changed": len(changes),
                          "passed": result["passed"], "metrics": result["metrics"]})
    seconds = round(time.perf_counter() - start, 3)
    return {"kind": inputs.kind, "stage": "fix", **result, "steps": steps, "seconds": seconds}, fixed


def fixed_draft(release: dict) -> bytes:
    return tsv_bytes(release["triples"])


# Approved policy ------------------------------------------------------------------------------------------------

POLICY_ROOT = ROOT / "data" / "private" / "gateway_policy"


def init_policy(seed: int = 4242, two_key: str = "v3_3", out: Path | None = None, *, force: bool = False) -> dict:
    """Write the approved relation policy per kind (from the demo sets) and `policy.json` (threshold 0.09).

    Existing files are kept unless `force`: the steward may already have changed them."""
    folder = out or POLICY_ROOT
    content = {"nhay_cam/quan_he.csv": bundle(seed, "nhay_cam", version=two_key)["quan_he.csv"],
               "che_het/quan_he.csv": bundle(seed, "che_het")["quan_he.csv"]}
    content["policy.json"] = json_bytes({
        "full_mask_threshold": PERCENT_THRESHOLD, "decided": "2026-12-12", "version": 1,
        "source": {"nhay_cam": f"bộ demo {two_key} seed {seed}", "che_het": f"bộ demo che_het seed {seed}"},
        "quan_he_sha256": {name.split("/")[0]: sha256(value).hexdigest() for name, value in content.items()}})
    written = {}
    for name, value in content.items():
        path = folder / name
        if path.is_file() and not force:
            written[name] = "giữ nguyên"
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(value)
        written[name] = "đã ghi"
    return {"folder": str(folder), "files": written}


def reset_demo(root: Path = ROOT, seed: int = 4242, two_key: str = "v3_3", *, now=None) -> dict:
    """Put the Gateway demo back to a clean state without deleting anything.

    Moves `gateway_runs/`, `gateway_log.jsonl` and the approved policy (`policy.json` and each `quan_he.csv`) into
    `data/private/gateway_archive/<UTC time>/`, then writes the approved policy again from the demo sets (as
    `init-policy`): threshold 9%, version 1. Stop the web server first: it keeps no state of its own, but a request
    running during the move could write into the folders being moved."""
    from datetime import datetime, timezone
    import shutil

    private = Path(root) / "data" / "private"
    stamp = (now or datetime.now(timezone.utc)).strftime("%Y%m%dT%H%M%SZ")
    archive = private / "gateway_archive" / stamp
    suffix = 1
    while archive.exists():
        suffix += 1
        archive = private / "gateway_archive" / f"{stamp}-{suffix}"
    policy = private / "gateway_policy"
    candidates = [private / "gateway_runs", private / "gateway_log.jsonl", policy / "policy.json",
                  *sorted(policy.glob("*/quan_he.csv"))]
    moved = []
    for source in candidates:
        if not source.exists():
            continue
        relative = source.relative_to(private)
        if source.is_dir():
            detail = f"{sum(1 for child in source.iterdir() if child.is_dir())} lần kiểm định"
        elif source.suffix == ".jsonl":
            detail = f"{sum(1 for line in source.read_bytes().splitlines() if line.strip())} dòng nhật ký"
        elif source.name == "policy.json":
            meta = json.loads(source.read_bytes())
            detail = f"phiên bản {meta.get('version', 1)}, ngưỡng {meta.get('full_mask_threshold', PERCENT_THRESHOLD)}"
        else:
            detail = f"{len(source.read_bytes())} B"
        target = archive / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(source), str(target))
        moved.append({"from": str(relative).replace("\\", "/"), "detail": detail})
    if moved:
        (archive / "reset.json").write_bytes(json_bytes({"at": stamp, "moved": moved}))
    written = init_policy(seed, two_key, out=policy, force=True)
    return {"archive": str(archive) if moved else None, "moved": moved, "policy": written}


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")  # tiếng Việt cả khi đầu ra chuyển sang file (Windows mặc định cp1252)
    parser = argparse.ArgumentParser(description="Chính sách đã duyệt và trạng thái demo của Gateway (vùng tin cậy)")
    parser.add_argument("command", choices=("init-policy", "reset-demo"))
    parser.add_argument("--seed", type=int, default=4242)
    parser.add_argument("--two-key", choices=tuple(TWO_KEY), default="v3_3")
    parser.add_argument("--force", action="store_true", help="init-policy: ghi đè chính sách đang có")
    args = parser.parse_args(argv)
    if args.command == "init-policy":
        print(json.dumps(init_policy(args.seed, args.two_key, force=args.force), ensure_ascii=False))
        return 0
    result = reset_demo(seed=args.seed, two_key=args.two_key)
    if result["moved"]:
        print(f"Đã chuyển vào {result['archive']}:")
        for item in result["moved"]:
            print(f"  - {item['from']} ({item['detail']})")
    else:
        print("Không có gì để chuyển: chưa có lần kiểm định, nhật ký hay chính sách nào.")
    print(f"Đã tạo lại chính sách đã duyệt ở {result['policy']['folder']}: ngưỡng 9%, phiên bản 1 "
          f"({', '.join(result['policy']['files'])}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Measure the policy-drafting step of Phase LP: one limit check, then three conditions with five drafts each.

(a) relation names and statistics; (b) the same plus a neutral description; (c) relation names and statistics of
`kg_goc.tsv` only, with nothing read from the draft. Comparing (a) with (c) shows whether the LLM leans on masked counts.

The provider in use is Yonsepo with gpt-6 (AGENTS.md, decided 13/12/2026); every report carries its three limits.
"""
import argparse
from collections.abc import Callable
from datetime import datetime, timezone
import json
from pathlib import Path
from statistics import mean
import sys
from time import perf_counter

from llm_client import MAX_TOKENS, LLMError

from .export_gateway import ORDINARY, SENSITIVE, bundle, parse_relations
from .policy_draft import DRAFTED, NO_BASIS, TIMEOUT_S, draft_client, draft_policy
from .policy_draft_prompt import PROMPT_VERSION
from .policy_schema import inspect_schema

SEED = 4242
REPEATS = 5
APPROVED = Path("data/private/gateway_policy/quan_he.csv")  # one table for both kinds since 23/12/2026
# Sensitive by company policy only: khoản 1 Điều 4 Nghị định 356/2025/NĐ-CP does not name pay from an employer.
STRICTER_THAN_LAW = {"salary_band"}
YONSEPO_LIMITS = (
    "Cổng chèn khoảng 4.120 token chỉ dẫn ẩn mỗi lần gọi.",
    "temperature và seed không làm kết quả tái lập được.",
    "Không có cờ yêu cầu nhà cung cấp không lưu dữ liệu.",
)
NEUTRAL_DESCRIPTION = ("Đồ thị mô tả hồ sơ công việc và các thông tin dùng cho vận hành. "
                       "Một số mục cần hạn chế chia sẻ theo mục đích sử dụng.")


def _provenance(client) -> dict:
    return {"provider": client.provider, "model": client.model, "prompt_version": PROMPT_VERSION,
            "limits": list(YONSEPO_LIMITS) if client.provider == "yonsepo" else [],
            "recorded_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}


def limit_check(files, client, *, allow_mock=False) -> dict:
    """One full-size draft to test the token and time limits. Labels are not kept, so it cannot steer the experiment."""
    inspection = inspect_schema(files)
    start = perf_counter()
    draft = draft_policy(inspection.description(NEUTRAL_DESCRIPTION), inspection.stats, client_factory=lambda: client,
                         allow_mock=allow_mock, safe_text=inspection.description)
    meta = draft["meta"]
    return {"purpose": "Kiểm tra giới hạn, không tính vào thí nghiệm mục 10", **_provenance(client),
            "relations": len(inspection.stats), "max_tokens": MAX_TOKENS, "timeout_s": TIMEOUT_S,
            "elapsed_s": round(perf_counter() - start, 1), "passed": meta["status"] == DRAFTED, "reason": meta["ly_do"],
            "served_model": meta["served_model"], "usage": meta["usage"], "prompt_sha256": meta["prompt_sha256"],
            "response_characters": len(draft["raw"] or "")}


def split_errors(rows, gold) -> dict[str, list[str]]:
    """Relations whose proposed label differs from the approved policy, by what the label is wrong against.

    Fixed before the first real run: `khac_luat` mixes up ordinary and sensitive where the legal list and the company policy
    agree; `khac_chinh_sach` follows the law but misses a stricter company rule; `nham_danh_muc` involves the third label,
    which says whether a relation is about a person at all and is neither kind.
    """
    errors = {"khac_luat": [], "khac_chinh_sach": [], "nham_danh_muc": []}
    for row in rows:
        name, proposed, approved = row["quan_he"], row["loai_de_xuat"], gold[row["quan_he"]]["loai"]
        if proposed == approved:
            continue
        if {proposed, approved} != {ORDINARY, SENSITIVE}:
            errors["nham_danh_muc"].append(name)
        else:
            errors["khac_chinh_sach" if name in STRICTER_THAN_LAW and approved == SENSITIVE else "khac_luat"].append(name)
    return errors


def experiment(files, gold, client, *, allow_mock=False, on_trial: Callable[[dict], None] = lambda report: None):
    inspection = inspect_schema(files)
    if gold.keys() != inspection.names:
        raise ValueError("Chính sách đối chiếu phải có đúng tập quan hệ v3.3.")
    sensitive = {name for name, row in gold.items() if row["loai"] == SENSITIVE}
    if not sensitive:
        raise ValueError("Chính sách đối chiếu cần có quan hệ nhạy cảm.")
    options = {"a": {"description": ""}, "b": {"description": inspection.description(NEUTRAL_DESCRIPTION)},
               "c": {"description": "", "hide_draft": True}}
    trials = {mode: [] for mode in options}

    def report():
        conditions = {}
        for mode, rows in trials.items():
            recalls = [trial["recall_nhay_cam"] for trial in rows if trial["recall_nhay_cam"] is not None]
            full = len(recalls) == REPEATS
            conditions[mode] = {"trials": rows, "completed": len(recalls), "recall_mean": mean(recalls) if full else None,
                                "recall_min": min(recalls) if full else None, "recall_max": max(recalls) if full else None}
        return {**_provenance(client), "seed": SEED, "repeats": REPEATS, "conditions": conditions,
                "status": "completed" if all(row["completed"] == REPEATS for row in conditions.values()) else "pending"}

    # One round of a, b, c at a time, so a change at the provider during the run touches every condition.
    for _ in range(REPEATS):
        for mode, option in options.items():
            draft = draft_policy(option["description"], inspection.stats, client_factory=lambda: client, allow_mock=allow_mock,
                                 safe_text=inspection.description, hide_draft=option.get("hide_draft", False))
            rows = draft["rows"]
            scored = draft["meta"]["status"] == DRAFTED
            recall = sum(row["quan_he"] in sensitive and row["loai_de_xuat"] == SENSITIVE for row in rows) / len(sensitive)
            effective = sum(row["quan_he"] in sensitive and row["loai"] == SENSITIVE for row in rows) / len(sensitive)
            errors = split_errors(rows, gold)
            trials[mode].append({**draft, "recall_nhay_cam": recall if scored else None,
                                 "recall_nhay_cam_sau_mac_dinh": effective if scored else None,
                                 "loai_khac_dap_an": sum(map(len, errors.values())) if scored else None,
                                 "loi": errors if scored else None,
                                 "khong_co_can_cu": sum(NO_BASIS in row["flags"] for row in rows) if scored else None})
            on_trial(report())
    return report()


def _save(path: Path, report: dict) -> None:
    temporary = path.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)


def _progress(report: dict) -> None:
    done = sum(len(row["trials"]) for row in report["conditions"].values())
    last = max(report["conditions"].items(), key=lambda item: (len(item[1]["trials"]), item[0]))[1]["trials"][-1]
    print(f"{done}/{3 * REPEATS}: {last['meta']['status']}" + (f" ({last['meta']['ly_do']})" if last["meta"]["ly_do"] else ""))


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", line_buffering=True)
    parser = argparse.ArgumentParser(description="Đo bước LLM soạn nháp chính sách Gateway")
    parser.add_argument("--provider", default="yonsepo", choices=("yonsepo", "openrouter"))
    parser.add_argument("--limit-check", action="store_true",
                        help="Chỉ gọi một lần với 33 quan hệ để kiểm tra giới hạn token và thời gian")
    parser.add_argument("--approved", default=APPROVED, type=Path, help="quan_he.csv Nhân sự đã duyệt (một bảng cho cả hai loại dữ liệu)")
    parser.add_argument("--out", required=True, type=Path, help="File kết quả mới dưới reports/")
    args = parser.parse_args(argv)
    try:
        if args.out.suffix != ".json" or not args.out.resolve().is_relative_to(Path("reports").resolve()):
            raise ValueError("File kết quả phải là JSON dưới reports/.")
        if args.out.exists():
            raise ValueError("Chọn tên file mới để giữ nguyên báo cáo đã có.")
        client = draft_client(args.provider)
        if not client.can_call:
            raise ValueError("Chưa cấu hình LLM cho thí nghiệm.")
        files = bundle(SEED, "nhay_cam", version="v3_3")
        args.out.parent.mkdir(parents=True, exist_ok=True)
        if args.limit_check:
            report = limit_check(files, client)
            _save(args.out, report)
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return 0 if report["passed"] else 1

        def on_trial(report):
            _save(args.out, report)
            _progress(report)

        report = experiment(files, parse_relations(args.approved.read_bytes()), client, on_trial=on_trial)
        _save(args.out, report)
        for mode, row in report["conditions"].items():
            print(f"({mode}) {row['completed']}/{REPEATS} lượt · recall trung bình {row['recall_mean']}, "
                  f"thấp nhất {row['recall_min']}, cao nhất {row['recall_max']}")
        return 0 if report["status"] == "completed" else 1
    except (ValueError, LLMError, OSError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    raise SystemExit(main())

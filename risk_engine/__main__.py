"""Chạy đánh giá Mạch v3 trong vùng tin cậy."""
import argparse
import json
from pathlib import Path
import sys

from company_rag.v3_dataset import DEFAULT_OUTPUT, EXPOSURE_LEVELS, RELEASE_LEVELS, load_dataset
from .experiment import REPORTS, RULES_ROOT, report_rules, run_grid, write_json


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    grid = commands.add_parser("grid", help="Chạy lưới đánh giá offline")
    rules = commands.add_parser("rules", help="Kiểm tra L_k và lưu bằng chứng riêng")
    for command in (grid, rules):
        command.add_argument("--seed", type=int, default=4242)
        command.add_argument("--data", type=Path)
    rules.add_argument("--level", choices=RELEASE_LEVELS, required=True)
    rules.add_argument("--exposure", choices=EXPOSURE_LEVELS, required=True)
    rules.add_argument("--k", type=int, choices=range(4), default=2)
    sources = commands.add_parser("sources", help="Phân rã nguồn và thử can thiệp trong vùng tin cậy")
    sources.add_argument("--seed", type=int, choices=(4242, 7), action="append")
    sources.add_argument("--jobs", type=int, choices=range(1, 9), default=1)
    worker = commands.add_parser("workflow", help="Xử lý yêu cầu của dự án trong tiến trình evaluator riêng")
    worker_mode = worker.add_mutually_exclusive_group()
    worker_mode.add_argument("--watch", action="store_true")
    worker_mode.add_argument("--pdf", action="store_true", help="In lại PDF của phiên bản đã kiểm toán")
    worker_mode.add_argument("--sync-grid", action="store_true", help="Nạp số đo tổng hợp của lưới vào PostgreSQL")
    reveal = commands.add_parser("reveal-file", help="Chuẩn bị một tệp danh tính để đọc cục bộ trong trình duyệt")
    reveal.add_argument("--seed", type=int, choices=(4242, 7), default=4242)
    reveal.add_argument("--target", required=True)
    agent = commands.add_parser("llm-agent", help="Thí nghiệm tác nhân trên đồ thị công ty giả lập đã công bố")
    agent.add_argument("--seed", type=int, choices=(4242, 7), default=4242)
    agent.add_argument("--level", choices=RELEASE_LEVELS, default="L3")
    agent.add_argument("--exposure", choices=EXPOSURE_LEVELS, default="mid")
    agent.add_argument("--limit", type=int, default=3)
    agent_mode = agent.add_mutually_exclusive_group()
    agent_mode.add_argument("--dry-run", action="store_true")
    agent_mode.add_argument("--verify", type=Path, help="Chấm lại từ bản ghi bằng chứng đã lưu")
    deal = commands.add_parser("deal", help="Thẩm định M&A: bản che hết L2 ghép với KG công khai của bên mua")
    deal.add_argument("--seed", type=int, choices=(4242, 7), default=4242)
    two_key = commands.add_parser("twokey", help="Đánh giá offline bản phát hành hai khóa của công ty giả lập")
    two_key.add_argument("operation", choices=("grid", "analysis", "llm-dry-run", "llm-verify", "llm-run", "llm-report", "diagnostic",
                                               "mitigate", "mitigation-report", "approve-mitigation", "followup",
                                               "prepare-web", "worker", "reveal-file", "audit-reveal-file", "audit-fix",
                                               "audit-current", "audit-over-masking"))
    two_key.add_argument("--seed", type=int, default=4242)
    two_key.add_argument("--variant", default="standard")
    two_key.add_argument("--with-public-upper", action="store_true")
    two_key.add_argument("--input-file", type=Path)
    two_key.add_argument("--proposal-id")
    two_key.add_argument("--simulate-steward", action="store_true")
    two_key.add_argument("--watch", action="store_true")
    two_key.add_argument("--corpus", default="15")
    two_key.add_argument("--target")
    two_key.add_argument("--limit", type=int, default=40, help="llm-run: số mã che lấy mẫu ngẫu nhiên có seed")
    args = parser.parse_args()
    if args.command == "twokey":
        if args.operation == "grid":
            from .two_key_experiment import grid as run_two_key_grid
            result = run_two_key_grid(args.seed, args.variant, run_upper=args.with_public_upper,
                                      progress=lambda corpus, exposure: print(f"{args.seed} {corpus} {exposure}",
                                                                              file=sys.stderr, flush=True))
        elif args.operation == "analysis":
            from .two_key_analysis import run_analysis
            result = run_analysis()
        elif args.operation == "llm-run":
            from .two_key_llm import run_local
            result = run_local(args.seed, args.variant, args.corpus, args.limit,
                               progress=lambda done, total, record: print(
                                   f"{done}/{total} {record['target']} " + ",".join(row["status"] for row in record["rounds"]),
                                   file=sys.stderr, flush=True))
        elif args.operation == "llm-report":
            from .two_key_llm import local_report
            result = local_report(args.seed, args.variant, args.corpus, args.limit)
        elif args.operation == "llm-dry-run":
            from .two_key_llm import dry_run
            result = dry_run(args.seed, args.variant)
        elif args.operation == "diagnostic":
            from .two_key_diagnostic import run_diagnostic
            result = run_diagnostic()
        elif args.operation == "mitigate":
            from .two_key_mitigation import run_mitigation
            result = run_mitigation(args.seed, args.variant,
                                    progress=lambda corpus, exposure: print(f"{args.seed} {corpus} {exposure}",
                                                                            file=sys.stderr, flush=True))
        elif args.operation == "mitigation-report":
            from .two_key_mitigation_report import build_report
            result = build_report()
        elif args.operation == "approve-mitigation":
            from .two_key_mitigation import approve_mitigation
            if args.proposal_id is None:
                parser.error("approve-mitigation cần --proposal-id đã được Steward duyệt.")
            result = approve_mitigation(args.proposal_id, simulate=args.simulate_steward)
        elif args.operation == "followup":
            from .two_key_m4_diagnostic import run_followup
            result = run_followup()
        elif args.operation == "prepare-web":
            from .two_key_web import prepare_web
            result = prepare_web()
        elif args.operation == "worker":
            from .two_key_web import run_worker
            result = run_worker(args.watch)
        elif args.operation == "reveal-file":
            from .two_key_web import prepare_reveal
            if args.target is None:
                parser.error("reveal-file cần --target.")
            result = {"file": str(prepare_reveal(args.seed, args.variant, args.corpus, args.target))}
        elif args.operation == "audit-reveal-file":
            from .two_key_auditoring import prepare_auditoring_reveal
            result = prepare_auditoring_reveal(args.seed, args.variant, args.corpus)
        elif args.operation == "audit-fix":
            from .two_key_auditoring import prepare_auditoring_fix
            result = prepare_auditoring_fix(args.seed, args.variant)
        elif args.operation == "audit-current":
            from .two_key_auditoring import prepare_auditoring_current_audit
            result = prepare_auditoring_current_audit(args.seed, args.variant)
        elif args.operation == "audit-over-masking":
            from .two_key_auditoring import prepare_auditoring_over_masking
            result = prepare_auditoring_over_masking(args.seed, args.variant, args.corpus)
        else:
            from .two_key_llm import verify_local
            if args.input_file is None:
                parser.error("llm-verify cần --input-file trong data/private/.")
            result = verify_local(args.seed, args.variant, args.input_file)
    elif args.command == "deal":
        from .deal import OUTPUT, run as run_deal
        summary = run_deal(args.seed, progress=lambda message: print(message, file=sys.stderr, flush=True))
        result = {"seed": args.seed, "greedy": summary["greedy"]["selected"], "stop": summary["greedy"]["stop"],
                  "summary": str(OUTPUT / str(args.seed) / "summary.json")}
    elif args.command == "llm-agent":
        from .llm_v3 import run_v3, verify_v3
        result = (verify_v3(args.seed, args.level, args.exposure, json.loads(args.verify.read_bytes())) if args.verify
                  else run_v3(args.seed, args.level, args.exposure, args.limit, args.dry_run))
    elif args.command == "workflow":
        from .workflow import run_workflow
        result = run_workflow(args.watch, pdf=args.pdf, sync=args.sync_grid)
    elif args.command == "reveal-file":
        from .workflow import prepare_reveal
        result = {"file": str(prepare_reveal(args.seed, args.target))}
    elif args.command == "grid":
        report = run_grid(args.seed, folder=args.data,
                          progress=lambda level, exposure: print(f"level={level}, e={exposure}", file=sys.stderr, flush=True))
        result = {"seed": args.seed, "cells": len(report["cells"]), "report": str(REPORTS / f"grid_L_{args.seed}.json")}
    elif args.command == "sources":
        from .risk_sources import run_sources
        seeds = sorted(set(args.seed or (4242, 7)))
        result = {"seeds": seeds, "cells": run_sources(seeds, jobs=args.jobs), "k": 2}
    else:
        manifest, artifacts = load_dataset(args.data or DEFAULT_OUTPUT / str(args.seed))
        if manifest["seed"] != args.seed:
            parser.error("Seed không khớp manifest.")
        report = report_rules(artifacts, args.seed, args.level, args.exposure, args.k)
        output = RULES_ROOT / str(args.seed) / f"{args.level}-{args.exposure}-k{args.k}.json"
        write_json(output, report)
        result = {"seed": args.seed, "subjects": report["subjects"], "violations": report["violations"],
                  "sensitive_first_subjects": report["sensitive_first_subjects"], "report": str(output)}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())

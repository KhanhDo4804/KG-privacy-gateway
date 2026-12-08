from __future__ import annotations

import argparse
import json
from pathlib import Path

from .common import CORPORA, DEMO, PRIVATE, ROOT, read_json, write_json


def status() -> dict:
    manifest_path = DEMO / "manifest.json"
    if not manifest_path.exists():
        return {"status": "not_prepared", "next": "python code.py download"}
    manifest = read_json(manifest_path)
    cases_path = DEMO / "cases.json"
    report = {
        "seed": manifest["seed"],
        "corpora": {rate: {key: row[key] for key in (
            "triples", "subjects", "moved_triples", "nine_offline_methods",
            "llm_agent", "llm_cached_subjects")}
            for rate, row in manifest["corpora"].items()},
        "paper_counts_match": manifest["paper_counts_match"],
        "paper_byte_equivalence": manifest["paper_byte_equivalence"],
        "paper_figure_1": read_json(cases_path)["paper_figure_1"]["status"]
                          if cases_path.exists() else "pending",
        "demo_root": "data/demo", "private_data_root": "data/private",
    }
    write_json(DEMO / "status.json", report)
    return report


def refresh_export(with_cases: bool = True) -> None:
    from .export import export_demo, select_cases, verify_privacy
    export_demo()
    if with_cases and (PRIVATE / "baseline_cache" / "05.jsonl").exists():
        select_cases()
    verify_privacy()
    status()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="FB15k-237 offline corpus and demo preparation")
    subparsers = parser.add_subparsers(dest="command")
    for name in ("download", "all"):
        command = subparsers.add_parser(name)
        command.add_argument("--mapping-file", type=Path,
                             help="Original author fb_wiki_mapping.tsv, if available")
    subparsers.add_parser("prepare", help="Build five corpora with upstream scripts and seed 4242")
    baseline = subparsers.add_parser("baselines", help="Cache six structural attacks and three controls")
    baseline.add_argument("--rate", choices=[*CORPORA, "all"], default="all")
    subparsers.add_parser("export", help="Export safe graph, predictions, and curated cases")
    subparsers.add_parser("verify", help="Check privacy and nested-corpus invariants")
    subparsers.add_parser("status")
    subparsers.add_parser("paper-flow", help="Sinh toàn cảnh và bản phát lại tổng hợp của các ca công khai")
    agent_import = subparsers.add_parser("llm-import", help="Import real upstream agent JSON results")
    agent_import.add_argument("--rate", choices=CORPORA, required=True)
    agent_import.add_argument("--input", type=Path, required=True)
    agent = subparsers.add_parser("llm-run", help="Run a separate closed-book agent experiment on published aliases")
    agent.add_argument("--rate", choices=[*CORPORA, "all"], default="05")
    agent.add_argument("--limit", type=int)
    agent.add_argument("--cases-only", action="store_true")
    agent.add_argument("--dry-run", action="store_true",
                       help="Construct evidence locally; make no API calls and no LLM cache")
    verify = subparsers.add_parser("llm-verify", help="Verify evidence and score a Phase 5 trace offline")
    verify.add_argument("--rate", choices=CORPORA, required=True)
    verify.add_argument("--input", type=Path, required=True)
    args = parser.parse_args(argv)
    command = args.command or "status"
    try:
        if command in ("download", "all"):
            from .download import download_inputs
            download_inputs(args.mapping_file)
        if command in ("prepare", "all"):
            from .corpus import prepare_corpora
            from .export import make_aliases
            prepare_corpora()
            make_aliases()
        if command in ("baselines", "all"):
            from .baselines import run_baselines
            rate = getattr(args, "rate", "all")
            run_baselines(None if rate == "all" else [rate])
        if command == "llm-import":
            from .llm import import_cache
            import_cache(args.rate, args.input)
        if command == "llm-run":
            from .llm import run_agent
            from llm_client import LLMClient
            if args.cases_only and args.rate != "05":
                raise ValueError("--cases-only requires --rate 05")
            client = LLMClient()
            for rate in CORPORA if args.rate == "all" else [args.rate]:
                run_agent(rate, args.limit, args.dry_run, args.cases_only, client)
        if command == "llm-verify":
            from .llm import verify_agent
            print(json.dumps(verify_agent(args.rate, args.input), ensure_ascii=False, indent=2))
        if command in ("prepare", "baselines", "all", "export", "llm-import"):
            refresh_export()
        if command == "verify":
            from .corpus import check_corpora
            from .export import verify_privacy
            check_corpora()
            verify_privacy()
        if command == "status":
            print(json.dumps(status(), ensure_ascii=False, indent=2))
        if command == "paper-flow":
            from .paper_flow import build_paper_flow
            manifest = build_paper_flow()
            print(f"data/demo/paper_flow/manifest.json ({len(manifest['cases'])} cases)")
    except (FileNotFoundError, ValueError, RuntimeError) as error:
        parser.exit(1, f"Error: {error}\n")
    return 0

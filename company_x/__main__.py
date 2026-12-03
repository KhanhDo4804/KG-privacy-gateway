"""Generate source tables, build a two-key graph, or verify saved artifacts."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from .generator import DEFAULT_CONFIG, DEFAULT_OUTPUT, generate_source, verify_source


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Generate and validate private Company X source tables")
    commands = parser.add_subparsers(dest="command", required=True)
    generate = commands.add_parser("generate", help="Generate eleven structured source tables; no LLM calls")
    generate.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    generate.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    for name in ("verify", "status"):
        command = commands.add_parser(name)
        command.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    from .graph import DEFAULT_DEMO
    for name in ("graph", "verify-graph", "corpora", "verify-corpora", "attacks", "verify-attacks"):
        command = commands.add_parser(name, help="Build or verify Company X graphs, MOVE corpora, and offline attacks")
        command.add_argument("--source", type=Path, default=DEFAULT_OUTPUT)
        command.add_argument("--demo", type=Path, default=DEFAULT_DEMO)
    args = parser.parse_args(argv)
    try:
        if args.command == "generate":
            manifest = generate_source(args.config, args.output)
            result = {"status": "passed", "seed": manifest["seed"],
                      "counts": {name: info["rows"] for name, info in manifest["files"].items()},
                      "stages": manifest["stages"], "output": str(args.output.resolve())}
        elif args.command in ("corpora", "verify-corpora"):
            from .corpora import prepare_corpora, verify_corpora
            result = (prepare_corpora if args.command == "corpora" else verify_corpora)(args.source, args.demo)
        elif args.command in ("attacks", "verify-attacks"):
            from .attacks import run_attacks, verify_attacks
            result = (run_attacks if args.command == "attacks" else verify_attacks)(args.source, args.demo)
        elif args.command in ("graph", "verify-graph"):
            from .graph import build_graph, verify_graph
            if args.command == "graph":
                manifest = build_graph(args.source, args.demo)
                result = {"status": "passed", "release_id": manifest["release_id"],
                          "corpora": manifest["corpora"], "stages": manifest["stages"],
                          "demo": str(args.demo.resolve())}
            else:
                result = verify_graph(args.source, args.demo)
        elif args.command == "status":
            result = {"structured_source": verify_source(args.output)}
            graph_manifest = args.output / "graph_manifest.json"
            result["graph_export"] = (json.loads(graph_manifest.read_text(encoding="utf-8"))["stages"]
                                      if graph_manifest.exists() else {"two_key_graph": "pending"})
            if (args.output / "corpora_manifest.json").exists():
                result["graph_export"]["move_corpora"] = "complete"
            if (args.output / "attacks_manifest.json").exists():
                result["graph_export"]["attacks"] = "nine_offline_methods_complete"
            result["graph_export"]["llm_agent"] = "pending"
            result["note"] = "Use verify-graph to validate the graph export at its demo path."
        else:
            result = verify_source(args.output)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (OSError, ValueError, RuntimeError) as error:
        parser.exit(1, f"Error: {error}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

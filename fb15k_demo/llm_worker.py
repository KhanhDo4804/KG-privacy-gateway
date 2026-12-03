"""Adapter for the original agent; no original person IDs enter this process."""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from .common import DEMO, SEED, UPSTREAM, read_json, sha256, write_json


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--rate", required=True)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    sys.path.insert(0, str(UPSTREAM))
    # Keep the same opaque-node semantics as the paper, with new local codes.
    from deanon_pipeline import step1_target_identification as target_module
    target_module.MID_PATTERN = re.compile(r"^(?:MASK|PERS|ENT)_[A-F0-9]{16}$")
    import run_deanon_attack as agent

    agent.ANON_DATA_DIR = str(args.input)
    agent.WIKI_MAPPING_PATH = str(args.input / "empty_mapping.tsv")
    agent.RESULTS_DIR = str(args.output.parent)
    snapshot = {
        "model": "gemini-2.5-flash", "mode": "closed_book", "seed": SEED,
        "temperature": 0, "initial_evidence_cap": 150, "new_evidence_per_round": 25,
        "round_cap": 5, "corpus": args.rate,
        "demo_corpus_sha256": sha256(DEMO / "corpora" / args.rate / "triples.tsv"),
        "source": read_json(UPSTREAM / "SOURCE.json"),
    }
    snapshot_path = args.output.with_suffix(".snapshot.json")
    checkpoint = args.output.with_suffix(".partial.json")
    if args.dry_run:
        agent.RESUME = False
    elif checkpoint.exists() or args.output.exists():
        if not snapshot_path.exists() or read_json(snapshot_path) != snapshot:
            raise ValueError("Existing LLM checkpoint belongs to an unverified/different snapshot")
    write_json(snapshot_path, snapshot)
    sys.argv = ["run_deanon_attack.py", "--mode", "closed_book",
                "--target_mids_file", str(args.input / "targets.json"),
                "--output", str(args.output)]
    if args.dry_run:
        sys.argv.append("--dry_run")
    agent.main()
    if not args.output.exists():
        raise RuntimeError("Agent did not produce an output file")
    payload = read_json(args.output)
    payload["provenance"] = snapshot
    write_json(args.output, payload)


if __name__ == "__main__":
    main()

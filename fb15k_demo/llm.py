"""Import genuine saved agent runs, or launch the original agent on safe aliases."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from .common import (CORPORA, DEMO, PRIVATE, ROOT, SEED, UPSTREAM, corpus_path,
                     read_json, sha256, write_json)


def import_cache(rate: str, source: Path, origin: str = "original") -> dict:
    source = source.resolve()
    files = sorted(source.glob("*.json")) if source.is_dir() else [source]
    if not files:
        raise ValueError("No JSON cache files found")
    aliases = read_json(PRIVATE / "identity_map.json")["aliases"]
    victims = read_json(corpus_path(rate) / "victims.json")
    safe_truth = {aliases[mid]: aliases[code] for mid, code in victims.items()}
    original_truth = {mid: code for mid, code in victims.items()}
    pattern = re.compile(r"(?<!\w)(?:" + "|".join(
        re.escape(key) for key in sorted(aliases, key=lambda key: (-len(key), key))) + r")(?!\w)")

    def scrub(value):
        if isinstance(value, str):
            return aliases.get(value) or pattern.sub(lambda match: aliases[match.group()], value)
        if isinstance(value, list):
            return [scrub(item) for item in value]
        if isinstance(value, dict):
            return {aliases.get(key, key): scrub(item) for key, item in value.items()}
        return value

    output = DEMO / "corpora" / rate / "llm_cache.jsonl"
    records = {}
    if output.exists():
        with output.open(encoding="utf-8") as handle:
            for line in handle:
                row = json.loads(line)
                records[row["target"]] = row
    imported, skipped = 0, 0
    source_hashes = {}
    for path in files:
        payload = read_json(path)
        if not isinstance(payload, dict) or "results" not in payload:
            raise ValueError(f"{path.name} is not an upstream agent result file")
        if payload.get("config", {}).get("dry_run"):
            raise ValueError("Dry-run evidence is not an LLM derivation cache")
        if payload.get("config", {}).get("mode", "closed_book") != "closed_book":
            raise ValueError("Expected the paper's closed-book protocol")
        expected_hash = payload.get("provenance", {}).get("demo_corpus_sha256")
        current_hash = sha256(DEMO / "corpora" / rate / "triples.tsv")
        if expected_hash and expected_hash != current_hash:
            raise ValueError("Agent cache belongs to a different graph snapshot")
        source_hashes[path.name] = sha256(path)
        for entry in payload["results"]:
            original_target = entry.get("mid", entry.get("target"))
            target = aliases.get(original_target, original_target)
            if target not in safe_truth:
                raise ValueError(f"Target in {path.name} is absent from selected corpus")
            stated_truth = entry.get("real_name")
            expected_truth = original_truth.get(original_target, safe_truth[target])
            if stated_truth and stated_truth not in (expected_truth, safe_truth[target]):
                raise ValueError("Cache answer key does not align with this corpus")
            rounds = entry.get("rounds") or []
            if not rounds or not any(round_.get("raw_response") for round_ in rounds):
                skipped += 1
                continue
            if any(str(round_.get("raw_response", "")).startswith(("[ERROR", "ERROR:"))
                   for round_ in rounds):
                skipped += 1
                continue
            safe = scrub({
                "target": original_target,
                "predictions": entry.get("predictions", []),
                "rounds": rounds,
                "conversation": entry.get("conversation", []),
                "rounds_used": entry.get("rounds_used", len(rounds)),
                "n_evidence": entry.get("n_evidence_final", entry.get("n_evidence")),
            })
            if re.search(r"/m/[a-z0-9_]+|(?<!\w)IND_\d{5}(?!\w)",
                         json.dumps(safe, ensure_ascii=False)):
                raise ValueError("Unmapped source identifier in agent cache; import aborted")
            safe["provenance"] = {
                "origin": origin, "source_sha256": source_hashes[path.name],
                "corpus": rate, "demo_corpus_sha256": current_hash,
                "source_graph_hash_verified": bool(expected_hash),
                "model": payload.get("provenance", {}).get("model", "not recorded in source file"),
            }
            if target in records:
                if {key: value for key, value in safe.items() if key != "provenance"} != {
                    key: value for key, value in records[target].items() if key != "provenance"
                }:
                    raise ValueError("Conflicting cached runs for one target; keep distinct experiments")
                continue
            records[target] = safe
            imported += 1
    if not imported and not records:
        raise ValueError("No completed LLM runs to import")
    output.parent.mkdir(parents=True, exist_ok=True)
    pending = output.with_suffix(".jsonl.tmp")
    with pending.open("w", encoding="utf-8", newline="\n") as handle:
        for target in sorted(records):
            handle.write(json.dumps(records[target], ensure_ascii=False, allow_nan=False) + "\n")
    pending.replace(output)
    report = {"corpus": rate, "cached_subjects": len(records), "new_imports": imported,
              "skipped_incomplete": skipped, "total_subjects": len(victims),
              "complete": len(records) == len(victims)}
    write_json(PRIVATE / "llm_imports" / f"{rate}.json", {**report, "sources": source_hashes})
    print(f"{rate}: imported {imported} genuine agent traces ({len(records)}/{len(victims)})", flush=True)
    return report


def run_agent(rate: str, limit: int | None = None, dry_run: bool = False,
              cases_only: bool = False) -> Path:
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
    if not dry_run and not os.getenv("GEMINI_API_KEY"):
        raise ValueError("Missing GEMINI_API_KEY in environment or project .env; no API call made")
    if limit is not None and limit <= 0:
        raise ValueError("--limit must be positive")
    if cases_only and rate != "05":
        raise ValueError("Curated cases are in corpus 05")
    aliases = read_json(PRIVATE / "identity_map.json")["aliases"]
    victims = read_json(corpus_path(rate) / "victims.json")
    safe_truth = {aliases[mid]: aliases[code] for mid, code in victims.items()}
    subjects = sorted(safe_truth)
    if cases_only:
        subjects = [case["target"] for case in read_json(DEMO / "cases.json")["cases"]]
    if limit:
        subjects = subjects[:limit]
    agent_input = PRIVATE / "agent_input" / rate
    agent_input.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(DEMO / "corpora" / rate / "triples.tsv", agent_input / "train.txt")
    # This evaluation-only map stays outside the demo. The original agent uses
    # it for scoring, never includes it in the LLM's evidence.
    write_json(agent_input / "victims.json", safe_truth)
    (agent_input / "empty_mapping.tsv").write_text("freebase_id\twikidata_id\tlabel\n", encoding="utf-8")
    write_json(agent_input / "targets.json", [{"mid": subject} for subject in subjects])
    output = PRIVATE / "llm_runs" / rate / ("dry_run.json" if dry_run else "agent.json")
    environment = {
        **os.environ, "PYTHONHASHSEED": str(SEED), "PYTHONUTF8": "1",
        "LLM_PROVIDER": "gemini", "GEMINI_MODEL": "gemini-2.5-flash",
        "MODEL_OVERRIDE": "gemini-2.5-flash", "LLM_SEED": str(SEED),
        "LLM_MAX_TOKENS": "14096", "SHOW_NEIGHBOR_PROFILES": "false",
        "CHECKPOINT_EVERY": "1",
    }
    arguments = [sys.executable, "-m", "fb15k_demo.llm_worker", "--rate", rate,
                 "--input", str(agent_input), "--output", str(output)]
    if dry_run:
        arguments.append("--dry-run")
    subprocess.run(arguments, cwd=ROOT, env=environment, check=True)
    if not dry_run:
        import_cache(rate, output, origin="new_run_on_sanitized_graph")
    return output

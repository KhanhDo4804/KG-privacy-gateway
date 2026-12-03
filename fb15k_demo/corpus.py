"""Run the paper's unmodified construction scripts in a private workspace."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from .common import (CORPORA, PRIVATE, RAW, SEED, UPSTREAM, WORK, corpus_path,
                     read_json, sha256, triples, write_json)
from .download import validate_raw


def run_stage(script: str, *arguments: str) -> None:
    environment = {**os.environ, "PYTHONHASHSEED": str(SEED), "PYTHONUTF8": "1"}
    subprocess.run([sys.executable, str(UPSTREAM / "corpus" / script), *arguments],
                   cwd=WORK, env=environment, check=True)


def check_corpora() -> dict:
    base = list(triples(corpus_path("00") / "train.txt"))
    manifest = {}
    moved_by_corpus = {}
    for rate in CORPORA:
        path = corpus_path(rate)
        graph = list(triples(path / "train.txt"))
        if len(graph) != 310116:
            raise ValueError(f"{rate}: expected 310116 triples")
        if any(before[1] != after[1] for before, after in zip(base, graph)):
            raise ValueError("MOVE must preserve triple order and relation")
        moved = {index for index, (before, after) in enumerate(zip(base, graph))
                 if before != after}
        moved_by_corpus[rate] = moved
        manifest[rate] = {"triples": len(graph), "moved_triples": len(moved),
                          "sha256": sha256(path / "train.txt"),
                          "subjects": len(read_json(path / "victims.json"))}
    inherited = moved_by_corpus["10"]
    if not inherited <= moved_by_corpus["15_nested"]:
        raise ValueError("Nested 15% must preserve all moved 10% triples")
    graph10 = list(triples(corpus_path("10") / "train.txt"))
    nested = list(triples(corpus_path("15_nested") / "train.txt"))
    if any(graph10[index] != nested[index] for index in inherited):
        raise ValueError("Nested corpus changed an inherited MOVE")
    return manifest


def prepare_corpora() -> dict:
    validate_raw()
    inputs = read_json(PRIVATE / "inputs_manifest.json")
    if sha256(RAW / "fb_wiki_mapping.tsv") != inputs["mapping_sha256"]:
        raise ValueError("Mapping changed after acquisition; register it using download --mapping-file")
    WORK.mkdir(parents=True, exist_ok=True)
    run_stage("step1_names_to_id.py")
    run_stage("step2_conditional_mask.py")
    for rate in ("05", "10", "15"):
        run_stage("step3_move_leak.py", "--rate", str(int(rate) / 100),
                  "--seed", str(SEED), "--output_dir", "data/" + CORPORA[rate])
    run_stage("step3_move_leak.py", "--rate", "0.15", "--seed", str(SEED),
              "--extend_from", "data/" + CORPORA["10"],
              "--output_dir", "data/" + CORPORA["15_nested"])
    counts = check_corpora()
    keys = read_json(WORK / "data" / "FB15k-237-id-base_KEY.json")
    # Equal counts are necessary checks, not proof of byte equivalence to an
    # unpublished author corpus. Keep that distinction in machine-readable output.
    counts_match = len(keys) == 4699 and counts["00"]["subjects"] == 2836
    report = {
        "seed": SEED, "source": read_json(UPSTREAM / "SOURCE.json"),
        "input_manifest": read_json(PRIVATE / "inputs_manifest.json"),
        "corpora": counts, "coded_persons": len(keys),
        "paper_counts_match": counts_match,
        "paper_byte_equivalence": "unverified: original corpus hashes not published",
    }
    write_json(PRIVATE / "corpora_manifest.json", report)
    if not counts_match:
        raise ValueError("Corpus differs from paper counts; inspect private manifest before using it")
    print("Five corpora ready; nested inheritance verified", flush=True)
    return report

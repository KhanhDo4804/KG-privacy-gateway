"""Precompute nine offline attacks; publish predictions and aggregate metrics only."""
from __future__ import annotations

from importlib.metadata import version
from pathlib import Path

from fb15k_demo.baselines import STRUCTURAL, CONTROLS
from .generator import DEFAULT_OUTPUT, ROOT
from .graph import DEFAULT_DEMO, _paths, _read, _json, _jsonl, _sha, _privacy_scan, _load_source, _rows, _safe_file, _require
from .corpora import CORPUS_IDS, read_public_corpus, verify_corpora, write_new_bundle
from .scoring import predict_corpus, evaluate_predictions

VERSION = "1.0.0"
PUBLIC_ATTACK_FILES = {f"corpora/{rate}/{name}" for rate in CORPUS_IDS for name in ("attacks.jsonl", "attacks_summary.json")} | {"attacks_manifest.json"}
PRIVATE_ATTACK_FILES = {f"baseline_cache/{rate}.jsonl" for rate in CORPUS_IDS} | {"attacks_manifest.json"}


def _payload(source: Path, demo: Path, progress=False) -> tuple[dict, dict, dict]:
    tables, config = _load_source(source)
    answers = _rows(_read(_safe_file(source, "evaluation/answer_keys.jsonl")))
    public, private, summaries = {}, {}, {}
    for rate in CORPUS_IDS:
        corpus = read_public_corpus(demo, rate)
        predictions, scores = predict_corpus(corpus, config["seed"], rate)
        evaluated, metrics = evaluate_predictions(predictions, scores, corpus["candidates"], answers)
        summary = {"dataset": "company_x", "corpus": rate, "by_subject_type": metrics,
                   "graph_sha256": _sha(_read(demo / f"corpora/{rate}/triples.tsv")),
                   "structural_attacks": list(STRUCTURAL), "controls": list(CONTROLS),
                   "ppr": {"alpha": 0.85, "iterations": 15, "dtype": "float32"},
                   "rank_rule": "unique positive top-1; ties and all-zero scores abstain",
                   "margin_rule": "top score minus second score within each method; not a probability",
                   "mrr_rule": "reciprocal of average tied rank over all candidates; null for random controls",
                   "llm_agent": "pending"}
        public[f"corpora/{rate}/attacks.jsonl"] = _jsonl(predictions)
        public[f"corpora/{rate}/attacks_summary.json"] = _json(summary)
        private[f"baseline_cache/{rate}.jsonl"] = _jsonl(evaluated)
        summaries[rate] = summary
        if progress:
            print(f"{rate}: {len(predictions)} subjects, nine offline methods scored", flush=True)
    manifest = {"dataset": "company_x", "version": VERSION,
                "move_manifest_sha256": _sha(_read(demo / "move_manifest.json")),
                "corpora": {rate: {"subjects": sum(row["subjects"] for row in summaries[rate]["by_subject_type"].values()),
                                   "graph_sha256": summaries[rate]["graph_sha256"]}
                            for rate in CORPUS_IDS},
                "methods_complete": 9, "llm_agent": "pending",
                "files": {name: _sha(raw) for name, raw in sorted(public.items())}}
    public["attacks_manifest.json"] = _json(manifest)
    for raw in public.values():
        _privacy_scan(raw, tables)
    provenance = {"dataset": "company_x", "version": VERSION, "seed": config["seed"],
                  "public_manifest_sha256": _sha(public["attacks_manifest.json"]),
                  "corpora_manifest_sha256": _sha(_read(source / "corpora_manifest.json")),
                  "dependencies": {name: version(name) for name in ("numpy", "scipy")},
                  "code_sha256": {name: _sha((ROOT / name).read_bytes()) for name in (
                      "company_x/attacks.py", "company_x/scoring.py", "fb15k_demo/baselines.py",
                      "external/paper/baselines/run_non_llm_baselines.py")},
                  "files": {name: _sha(raw) for name, raw in sorted(private.items())}}
    private["attacks_manifest.json"] = _json(provenance)
    return manifest, public, private


def run_attacks(source_root=DEFAULT_OUTPUT, demo_root=DEFAULT_DEMO) -> dict:
    source, demo = _paths(source_root, demo_root)
    verify_corpora(source, demo)
    manifest, public, private = _payload(source, demo, progress=True)
    write_new_bundle(source, demo, private, public)
    return manifest


def verify_attacks(source_root=DEFAULT_OUTPUT, demo_root=DEFAULT_DEMO, *, verify_inputs=True) -> dict:
    source, demo = _paths(source_root, demo_root)
    if verify_inputs:
        verify_corpora(source, demo)
    manifest, public, private = _payload(source, demo)
    for root, files in ((source, private), (demo, public)):
        for name, expected in files.items():
            _require(_read(_safe_file(root, name)) == expected, f"Attack cache/content/hash mismatch: {name}")
    return {"status": "passed", "corpora": manifest["corpora"], "methods_complete": 9, "llm_agent": "pending"}

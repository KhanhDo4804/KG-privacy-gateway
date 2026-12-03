"""Seeded head-only MOVE corpora, with immutable base graph and private logs."""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
import hashlib
from pathlib import Path
import random
import re

from .generator import DEFAULT_OUTPUT
from .graph import (DEFAULT_DEMO, _decode, _json, _jsonl, _load_source, _paths,
                    _privacy_scan, _read, _require, _rows, _safe_file, _sha, verify_graph)
from .projection import WORKFLOW_ROLES, check_projection_config

CORPUS_IDS = ("00", "05", "10", "15", "15_nested", "systematic_project")
GRAPH_FILES = ("triples.tsv", "entities.jsonl", "subjects.json", "candidates.json", "summary.json")
PUBLIC_EXTRA_FILES = {f"corpora/{rate}/{name}" for rate in CORPUS_IDS[1:] for name in GRAPH_FILES} | {"move_manifest.json"}
PRIVATE_EXTRA_FILES = {f"evaluation/move_events/{rate}.jsonl" for rate in CORPUS_IDS} | {"corpora_manifest.json"}
VERSION = "1.0.0"


def rng(seed: int, stream: str) -> random.Random:
    return random.Random(int.from_bytes(hashlib.sha256(f"company-x-experiments-v1:{seed}:{stream}".encode()).digest(), "big"))


def _check_policy(config: dict) -> None:
    check_projection_config(config)
    employee_predicates = ["member_of_department", "works_at_branch", "reports_to",
                           "has_job_title", "works_on_project", "leads_project"]
    if config["schema_version"] == "1.1.0":
        employee_predicates.extend(WORKFLOW_ROLES)
    _require(config["move_policy"] == {
        "operation": "replace_endpoint_not_copy", "endpoint": "head",
        "selection_scope": "all_eligible_triples_per_subject_type", "rng_scope": "corpus_and_subject_type",
        "quota": "floor(rate * eligible_count + 0.5)", "minimum_moves_per_subject": 0,
        "eligible_count_from": "00", "auto_reverse_edges": False,
        "eligible_predicates": {
            "employee": employee_predicates,
            "contract": ["contract_for_customer", "managed_by_employee", "has_contract_type"],
        }}, "Unsupported MOVE policy")
    expected = [
        {"id": "00", "kind": "random", "rate": 0.0}, {"id": "05", "kind": "random", "rate": 0.05},
        {"id": "10", "kind": "random", "rate": 0.10}, {"id": "15", "kind": "random", "rate": 0.15},
        {"id": "15_nested", "kind": "nested", "rate": 0.15, "extends": "10"},
        {"id": "systematic_project", "kind": "systematic", "subject_type": "employee", "predicate": "works_on_project", "fraction": 1.0},
    ]
    _require(config["corpora"] == expected, "Unsupported corpus definitions")


def parse_triples(raw: bytes) -> list[tuple[str, str, str]]:
    rows = [tuple(line.split("\t")) for line in raw.decode("utf-8").splitlines()]
    _require(all(len(row) == 3 and all(row) for row in rows) and len(rows) == len(set(rows)), "Invalid or duplicate triples")
    return rows


def read_public_corpus(demo: Path, rate: str) -> dict:
    _require(rate in CORPUS_IDS, "Unknown corpus")
    prefix = f"corpora/{rate}"
    return {"triples": parse_triples(_read(_safe_file(demo, f"{prefix}/triples.tsv"))),
            "entities": _rows(_read(_safe_file(demo, f"{prefix}/entities.jsonl"))),
            "subjects": _decode(_read(_safe_file(demo, f"{prefix}/subjects.json"))),
            "candidates": _decode(_read(_safe_file(demo, f"{prefix}/candidates.json")))}


def make_corpora(base: dict, answer_keys: list[dict], config: dict) -> dict:
    """Draw only from public ordinary edges; private keys specify replacement heads."""
    _check_policy(config)
    triples = [tuple(row) for row in base["triples"]]
    _require(len(triples) == len(set(triples)), "Duplicate base triples")
    kind_by_id = {row["id"]: row["type"] for row in base["entities"]}
    mask_of = {row["identified_key"]: row["masked_key"] for row in answer_keys}
    _require(len(mask_of) == len(answer_keys), "Duplicate answer keys")
    pools = {kind: sorted(triple for triple in triples if triple[0] in mask_of
                          and kind_by_id[triple[0]] == kind
                          and triple[1] in config["move_policy"]["eligible_predicates"][kind])
             for kind in ("employee", "contract")}
    selected_by_rate = {}
    results = {}
    for spec in config["corpora"]:
        rate = spec["id"]
        selected = set()
        for kind, pool in pools.items():
            if spec["kind"] == "systematic":
                draw = {triple for triple in pool if kind == spec["subject_type"] and triple[1] == spec["predicate"]}
            else:
                quota = int((Decimal(str(spec["rate"])) * len(pool)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
                inherited = (selected_by_rate[spec["extends"]] & set(pool)) if spec["kind"] == "nested" else set()
                available = [triple for triple in pool if triple not in inherited]
                draw = inherited | set(rng(config["seed"], f"move:{rate}:{kind}").sample(available, quota - len(inherited)))
            selected.update(draw)
        selected_by_rate[rate] = selected
        moved = [(mask_of[h], r, t) if (h, r, t) in selected else (h, r, t) for h, r, t in triples]
        _require(len(moved) == len(set(moved)) == len(triples), "MOVE changed the triple count or merged edges")
        events = [{"corpus_id": rate, "subject_type": kind_by_id[h], "masked_key": mask_of[h],
                   "before_triple": [h, r, t], "after_triple": [mask_of[h], r, t],
                   "reason": "systematic" if spec["kind"] == "systematic" else "random"}
                  for h, r, t in sorted(selected)]
        stats = {}
        for kind, pool in pools.items():
            changed = [row for row in events if row["subject_type"] == kind]
            stats[kind] = {"eligible_triples": len(pool), "moved_triples": len(changed),
                           "realized_fraction": len(changed) / len(pool) if pool else 0.0,
                           "subjects_with_moves": len({row["masked_key"] for row in changed})}
        results[rate] = {"triples": moved, "events": events,
                         "summary": {"corpus": rate, "policy": spec["kind"], "requested_rate": spec.get("rate"),
                                     "moved_triples": len(events), "by_subject_type": stats}}
    _require(selected_by_rate["10"] <= selected_by_rate["15_nested"], "Nested corpus dropped a 10% MOVE")
    return results


def write_new_bundle(source: Path, demo: Path, private: dict[str, bytes], public: dict[str, bytes]) -> None:
    """Preflight both stores before any mutation, and never replace existing bytes."""
    for root, files in ((source, private), (demo, public)):
        for name, data in files.items():
            path = _safe_file(root, name)
            if path.exists():
                _require(path.is_file() and _read(path) == data, f"Existing {name} differs; use a separate release")
    for root, files in ((demo, public), (source, private)):
        for name, data in files.items():
            path = _safe_file(root, name)
            if not path.exists():
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open("xb") as stream:
                    stream.write(data)


def _payload(source: Path, demo: Path) -> tuple[dict, dict, dict]:
    tables, config = _load_source(source)
    base = read_public_corpus(demo, "00")
    answers = _rows(_read(_safe_file(source, "evaluation/answer_keys.jsonl")))
    corpora = make_corpora(base, answers, config)
    base_manifest = _decode(_read(demo / "manifest.json"))
    base_summary = _decode(_read(demo / "corpora/00/summary.json"))
    public, private = {}, {}
    for rate in CORPUS_IDS:
        result = corpora[rate]
        private[f"evaluation/move_events/{rate}.jsonl"] = _jsonl(result["events"])
        if rate != "00":
            prefix = f"corpora/{rate}"
            public[f"{prefix}/triples.tsv"] = "".join("\t".join(row) + "\n" for row in result["triples"]).encode("utf-8")
            for name in ("entities.jsonl", "subjects.json", "candidates.json"):
                public[f"{prefix}/{name}"] = _read(demo / "corpora/00" / name)
            public[f"{prefix}/summary.json"] = _json({**base_summary, **result["summary"]})
    graph_hashes = {rate: _sha(_read(demo / "corpora/00/triples.tsv") if rate == "00"
                                  else public[f"corpora/{rate}/triples.tsv"]) for rate in CORPUS_IDS}
    manifest = {"dataset": "company_x", "version": VERSION, "base_release_id": base_manifest["release_id"],
                "base_manifest_sha256": _sha(_read(demo / "manifest.json")),
                "corpora": {rate: {**corpora[rate]["summary"], "graph_sha256": graph_hashes[rate]} for rate in CORPUS_IDS},
                "nested_preserves_10": True, "attacks": "pending",
                "files": {name: _sha(raw) for name, raw in sorted(public.items())}}
    public["move_manifest.json"] = _json(manifest)
    for raw in public.values():
        _privacy_scan(raw, tables)
    private_manifest = {"version": VERSION, "seed": config["seed"],
                        "generator_sha256": _sha(Path(__file__).read_bytes()),
                        "source_graph_manifest_sha256": _sha(_read(source / "graph_manifest.json")),
                        "move_manifest_sha256": _sha(public["move_manifest.json"]),
                        "files": {name: _sha(raw) for name, raw in sorted(private.items())}}
    private["corpora_manifest.json"] = _json(private_manifest)
    return manifest, public, private


def prepare_corpora(source_root=DEFAULT_OUTPUT, demo_root=DEFAULT_DEMO) -> dict:
    source, demo = _paths(source_root, demo_root)
    verify_graph(source, demo, include_extensions=False)
    if (source / "corpora_manifest.json").exists() and (demo / "move_manifest.json").exists():
        verify_corpora(source, demo, verify_base=False)
        return _decode(_read(demo / "move_manifest.json"))
    manifest, public, private = _payload(source, demo)
    write_new_bundle(source, demo, private, public)
    return manifest


def verify_corpora(source_root=DEFAULT_OUTPUT, demo_root=DEFAULT_DEMO, *, verify_base=True) -> dict:
    source, demo = _paths(source_root, demo_root)
    if verify_base:
        verify_graph(source, demo, include_extensions=False)
    manifest, public, private = _payload(source, demo)
    for root, files in ((source, private), (demo, public)):
        for name, expected in files.items():
            if name == "corpora_manifest.json":
                # The generator hash records the code used when this immutable
                # release was produced. A compatible newer verifier recomputes
                # every artifact, hash and policy, but preserves that history.
                stored = _decode(_read(_safe_file(root, name)))
                historical_hash = stored.get("generator_sha256") if isinstance(stored, dict) else None
                _require(isinstance(historical_hash, str)
                         and re.fullmatch(r"[0-9a-f]{64}", historical_hash) is not None,
                         "Invalid corpus generator provenance")
                expected_manifest = _decode(expected)
                expected_manifest["generator_sha256"] = historical_hash
                expected = _json(expected_manifest)
            _require(_read(_safe_file(root, name)) == expected, f"Corpus content/hash/policy mismatch: {name}")
    return {"status": "passed", "corpora": manifest["corpora"], "nested_preserves_10": True}

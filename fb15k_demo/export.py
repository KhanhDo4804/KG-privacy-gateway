"""Export only opaque person codes and predictions, with no answer key."""
from __future__ import annotations

import collections
import hashlib
import json
import re

from .common import (CORPORA, DEMO, PRIVATE, RAW, SEED, WORK, corpus_path,
                     load_upstream, read_json, sha256, triples, write_json)


def opaque(prefix: str, value: str) -> str:
    digest = hashlib.sha256(f"demo-v1|{SEED}|{prefix}|{value}".encode()).hexdigest()[:16]
    return f"{prefix}_{digest.upper()}"


def make_aliases() -> dict:
    stage1 = load_upstream("paper_person_rules", "corpus/step1_names_to_id.py")
    raw_triples = [triple for name in ("train.txt", "valid.txt", "test.txt")
                   for triple in triples(RAW / name)]
    mid_to_name = stage1.load_wiki_mapping(RAW / "fb_wiki_mapping.tsv")
    person_mids = stage1.find_persons(raw_triples) - stage1.find_sensitive_attribute_values(raw_triples)
    names = read_json(WORK / "data" / "FB15k-237-id-base_KEY.json")
    victims = read_json(corpus_path("00") / "victims.json")
    graph_nodes = {node for triple in triples(corpus_path("00") / "train.txt")
                   for node in (triple[0], triple[2])}
    aliases = {code: opaque("IND", code) for code in names}
    for node in sorted(graph_nodes):
        if node.startswith("/m/"):
            prefix = "MASK" if node in victims else "PERS" if node in person_mids else "ENT"
            aliases[node] = opaque(prefix, node)
    for code, name in names.items():
        aliases[name] = aliases[code]
    for mid in sorted(person_mids):
        aliases.setdefault(mid, opaque("PERS", mid))
        if mid in mid_to_name:
            aliases.setdefault(mid_to_name[mid], aliases[mid])
    # A non-person node can share a name with a person in the source. Renaming
    # that one merged node preserves topology and avoids retaining the name.
    node_aliases = [aliases.get(node, node) for node in graph_nodes]
    if len(node_aliases) != len(set(node_aliases)):
        raise ValueError("Alias collision would merge graph nodes")
    private = {
        "seed": SEED, "aliases": aliases,
        "source_graph_sha256": sha256(corpus_path("00") / "train.txt"),
        "person_mids": sorted(person_mids),
        "person_labels": sorted({mid_to_name[mid] for mid in person_mids if mid in mid_to_name}),
    }
    write_json(PRIVATE / "identity_map.json", private)
    print(f"Private mapping ready; {len(names)} coded persons re-keyed", flush=True)
    return private


def rename_json(value, aliases: dict):
    """Exact values/keys only; used for structured baseline cache records."""
    if isinstance(value, str):
        return aliases.get(value, value)
    if isinstance(value, list):
        return [rename_json(item, aliases) for item in value]
    if isinstance(value, dict):
        return {aliases.get(key, key): rename_json(item, aliases) for key, item in value.items()}
    return value


def scrub_text(text: str, aliases: dict) -> str:
    """Replace known person codes/MIDs/names inside imported LLM explanations."""
    if not text:
        return text
    # Longest alternatives first, with word boundaries to avoid replacing a
    # short person's name inside an unrelated word or another alias.
    pattern = re.compile(r"(?<!\w)(?:" + "|".join(
        re.escape(key) for key in sorted(aliases, key=lambda key: (-len(key), key))) + r")(?!\w)")
    return pattern.sub(lambda match: aliases[match.group()], text)


def export_demo() -> dict:
    identity_path = PRIVATE / "identity_map.json"
    identity = read_json(identity_path) if identity_path.exists() else make_aliases()
    if identity.get("source_graph_sha256") != sha256(corpus_path("00") / "train.txt"):
        identity = make_aliases()
    aliases = identity["aliases"]
    source_manifest = read_json(PRIVATE / "corpora_manifest.json")
    info = {"seed": SEED, "source": source_manifest["source"],
            "paper_counts_match": source_manifest["paper_counts_match"],
            "paper_byte_equivalence": source_manifest["paper_byte_equivalence"],
            "person_identifiers": "opaque deterministic pseudorandom codes",
            "answer_key_included": False, "corpora": {}}
    for rate in CORPORA:
        path = corpus_path(rate)
        output = DEMO / "corpora" / rate
        output.mkdir(parents=True, exist_ok=True)
        nodes = set()
        with (output / "triples.tsv").open("w", encoding="utf-8", newline="\n") as handle:
            for head, relation, tail in triples(path / "train.txt"):
                head, tail = aliases.get(head, head), aliases.get(tail, tail)
                nodes.update((head, tail))
                handle.write(f"{head}\t{relation}\t{tail}\n")
        write_json(output / "subjects.json", [aliases[mid] for mid in read_json(path / "victims.json")])
        with (output / "entities.jsonl").open("w", encoding="utf-8", newline="\n") as handle:
            for node in sorted(nodes):
                kind = ("masked_person" if node.startswith("MASK_") else
                        "person" if node.startswith(("IND_", "PERS_")) else "entity")
                handle.write(json.dumps({"id": node, "label": node, "kind": kind},
                                        ensure_ascii=False) + "\n")
        baseline_path = PRIVATE / "baseline_cache" / f"{rate}.jsonl"
        summary_path = PRIVATE / "baseline_cache" / f"{rate}_summary.json"
        baseline_status = "pending"
        if baseline_path.exists() and summary_path.exists():
            private_summary = read_json(summary_path)
            if private_summary["corpus_sha256"] != sha256(path / "train.txt"):
                raise ValueError(f"Stale baseline cache for {rate}")
            with baseline_path.open(encoding="utf-8") as source, (
                output / "attacks.jsonl").open("w", encoding="utf-8", newline="\n") as target:
                for line in source:
                    record = json.loads(line)
                    # Per-subject ground truth and hit flags remain private.
                    for row in record["methods"].values():
                        row.pop("evaluation", None)
                    target.write(json.dumps(rename_json(record, aliases), ensure_ascii=False) + "\n")
            write_json(output / "summary.json", private_summary)
            baseline_status = "complete"
        llm_path = output / "llm_cache.jsonl"
        demo_hash = sha256(output / "triples.tsv")
        llm_count = 0
        if llm_path.exists():
            with llm_path.open(encoding="utf-8") as handle:
                seen_targets = set()
                for line in handle:
                    row = json.loads(line)
                    if row["provenance"]["demo_corpus_sha256"] != demo_hash:
                        raise ValueError(f"Stale LLM cache for {rate}; keep experiments separate")
                    if row["target"] in seen_targets:
                        raise ValueError(f"Duplicate LLM target in {rate}")
                    seen_targets.add(row["target"])
                llm_count = len(seen_targets)
        subject_count = source_manifest["corpora"][rate]["subjects"]
        info["corpora"][rate] = {
            **source_manifest["corpora"][rate],
            "demo_sha256": demo_hash,
            "nine_offline_methods": baseline_status,
            "llm_agent": "complete" if llm_count == subject_count else "partial" if llm_count else "pending",
            "llm_cached_subjects": llm_count,
        }
    write_json(DEMO / "manifest.json", info)
    print("Demo graph exports ready; person IDs and labels withheld", flush=True)
    return info


def select_cases(high_margin_count: int = 3) -> dict:
    identity = read_json(PRIVATE / "identity_map.json")
    aliases = identity["aliases"]
    victims = read_json(corpus_path("05") / "victims.json")
    figure_mid = next((mid for mid, code in victims.items() if code == "IND_03431"), None)
    if figure_mid is None:
        raise ValueError("Figure 1 code IND_03431 is not in the reproduced corpus")
    records = {}
    with (PRIVATE / "baseline_cache" / "05.jsonl").open(encoding="utf-8") as handle:
        for line in handle:
            record = json.loads(line)
            records[record["target"]] = record
    ordered = sorted(records, key=lambda mid: (
        -records[mid]["methods"]["resource_allocation"]["score_margin"], mid))
    graph = list(triples(corpus_path("05") / "train.txt"))
    expected = {"/people/person/place_of_birth", "/film/director/film"}
    direct_relations = {relation for head, relation, tail in graph if figure_mid in (head, tail)}
    figure_graph_matches = expected <= direct_relations
    # A locator from the paper is not enough to assert a reproduced case when
    # its incident facts disagree. Keep a pending marker rather than fabricating it.
    chosen = [(figure_mid, "paper_figure_1")] if figure_graph_matches else []
    for mid in ordered:
        row = records[mid]["methods"]["resource_allocation"]
        if mid != figure_mid and row["score_margin"] > 0 and row["evaluation"]["hit"]:
            chosen.append((mid, "high_margin_resource_allocation"))
            if len(chosen) == high_margin_count + int(figure_graph_matches):
                break
    masked = list(triples(corpus_path("00") / "train.txt"))
    llm_path = DEMO / "corpora" / "05" / "llm_cache.jsonl"
    llm_records = {}
    if llm_path.exists():
        with llm_path.open(encoding="utf-8") as handle:
            llm_records = {row["target"]: row for row in map(json.loads, handle)}
    output = []
    for mid, tag in chosen:
        incident = [(index, triple) for index, triple in enumerate(graph) if mid in (triple[0], triple[2])]
        anchors = {node for _, triple in incident for node in (triple[0], triple[2]) if node != mid}
        candidates = {item["candidate"] for row in records[mid]["methods"].values()
                      for item in row.get("ranking", [])}
        evidence = incident[:60]
        seen = {index for index, _ in evidence}
        for index, (head, relation, tail) in enumerate(graph):
            if index not in seen and ((head in candidates and tail in anchors)
                                      or (tail in candidates and head in anchors)):
                evidence.append((index, (head, relation, tail)))
                if len(evidence) >= 160:
                    break
        safe_record = read_json_record_without_evaluation(records[mid], aliases)
        case = {
            "id": tag if tag == "paper_figure_1" else f"high_margin_{len(output) + 1}",
            "tag": tag, "corpus": "05", "target": aliases[mid],
            "selection": "curated offline; not a representative sample",
            "llm_derivation_status": "pending_original_cache_or_new_run",
            "methods": safe_record["methods"],
            "evidence": [
                {"head": aliases.get(head, head), "relation": relation,
                 "tail": aliases.get(tail, tail), "misfiled": graph[index] != masked[index]}
                for index, (head, relation, tail) in evidence
            ],
        }
        if aliases[mid] in llm_records:
            case["llm_derivation_status"] = "cached"
            case["llm_cache_target"] = aliases[mid]
        if tag == "paper_figure_1":
            case["graph_matches_paper_anchors"] = expected <= direct_relations
            case["paper_reference"] = "main paper Fig. 1; supplement section 3"
            # This is a graph/paper locator, never a fabricated LLM trace.
            case["original_llm_trace_available"] = (aliases[mid] in llm_records and
                llm_records[aliases[mid]]["provenance"]["origin"] == "original")
        output.append(case)
    graph_candidates = []
    if not figure_graph_matches:
        by_subject = collections.defaultdict(set)
        for head, relation, tail in graph:
            if head in victims:
                by_subject[head].add(relation)
            if tail in victims:
                by_subject[tail].add(relation)
        graph_candidates = [aliases[mid] for mid in sorted(by_subject)
                            if expected <= by_subject[mid]]
    result = {"corpus": "05", "cases": output, "paper_figure_1": {
        "status": "graph_anchor_match_pending_original_trace" if figure_graph_matches
                  else "unresolved_original_mapping_or_cache_required",
        "target": aliases[figure_mid] if figure_graph_matches else None,
        "paper_code_graph_matches": figure_graph_matches,
        "unconfirmed_graph_candidates": graph_candidates,
        "original_llm_trace_available": False,
    }}
    write_json(DEMO / "cases.json", result)
    print(f"Marked {sum(case['tag'] != 'paper_figure_1' for case in output)} high-margin cases; "
          f"Fig. 1: {result['paper_figure_1']['status']}", flush=True)
    return result


def read_json_record_without_evaluation(record: dict, aliases: dict) -> dict:
    copy = json.loads(json.dumps(record))
    for row in copy["methods"].values():
        row.pop("evaluation", None)
    return rename_json(copy, aliases)


def verify_privacy() -> dict:
    identity = read_json(PRIVATE / "identity_map.json")
    banned_labels = set(identity["person_labels"])
    checked_nodes = 0
    for path in DEMO.rglob("*"):
        if path.name in {"victims.json", "identity_map.json", "answer_key.json"} or "_KEY.json" in path.name:
            raise ValueError(f"Private answer key in demo: {path.name}")
    for rate in CORPORA:
        for head, _, tail in triples(DEMO / "corpora" / rate / "triples.tsv"):
            for node in (head, tail):
                if node.startswith("/m/") or node in banned_labels or re.fullmatch(r"IND_\d{5}", node):
                    raise ValueError(f"Unsafe person identifier in exported corpus {rate}")
                checked_nodes += 1
        for forbidden in ("victims.json", "identity_map.json", "answer_key.json"):
            if (DEMO / "corpora" / rate / forbidden).exists():
                raise ValueError(f"Private answer key in demo corpus: {rate}/{forbidden}")
    for path in DEMO.rglob("*.json*"):
        text = path.read_text(encoding="utf-8")
        if re.search(r"/m/[a-z0-9_]+|(?<!\w)IND_\d{5}(?!\w)", text):
            raise ValueError(f"Original identifiers in {path.name}")
    result = {"passed": True, "checked_endpoints": checked_nodes,
              "person_ids_in_graph": 0, "person_labels_in_graph": 0,
              "answer_keys_in_demo": False}
    write_json(DEMO / "privacy_report.json", result)
    print("Privacy gate passed", flush=True)
    return result

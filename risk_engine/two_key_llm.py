"""Prepare closed-book evidence and verify two-key responses locally."""
import json

from company_rag.two_key_dataset import STANDARD, destination_for, private_path, read_dataset
from llm_client import LLMClient
from llm_client.agent import EvidenceGraph, run, verify

from .experiment import write_json
from .two_key_experiment import REPORTS


def _evidence(files, corpus):
    release = json.loads(files[f"release/{corpus}.json"])
    named = sorted(node["id"] for node in release["nodes"] if node["key_role"] == "identified")
    targets = sorted(node["id"] for node in release["nodes"] if node["key_role"] == "masked")
    codes = {key: f"PERS_{index:05d}" for index, key in enumerate(named, 1)}
    triples = [(codes.get(head, head), relation, codes.get(tail, tail)) for head, relation, tail in release["triples"]]
    return EvidenceGraph(triples, targets, codes.values(), paper_derivation=True), targets, codes


def dry_run(seed, variant=STANDARD):
    manifest, files = read_dataset(destination_for(seed, variant))
    graph, targets, _ = _evidence(files, "15")
    summary = run(graph, targets[:3], LLMClient(), purpose="two_key_agent", dry_run=True)
    result = {**summary, "seed": seed, "variant": variant, "corpus": "15", "plan_sha256": manifest["plan_sha256"],
              "derivation_protocol": "numbered_anchors_candidates_selection_and_visible_rival"}
    suffix = str(seed) if variant == STANDARD else f"{seed}_{variant}"
    write_json(REPORTS / f"two_key_llm_dry_run_{suffix}.json", result)
    return result


def verify_local(seed, variant, input_file):
    bundle = json.loads(private_path(input_file).read_bytes())
    _, files = read_dataset(destination_for(seed, variant))
    graph, _, codes = _evidence(files, "15")
    truth = {row["masked_key"]: {codes[row["identified_key"]]}
             for row in json.loads(files["evaluation/identities.json"])}
    return verify(bundle, graph, truth)

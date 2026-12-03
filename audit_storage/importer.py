"""Offline import with explicit public/private boundaries and verified snapshots."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from audit_demo.service import AuditService, DATASET_SPECS, ROOT
from .neo4j_store import Neo4jStore
from .postgres import PostgresStore
from .settings import Settings


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def stores(settings: Settings) -> tuple[Neo4jStore, PostgresStore]:
    settings.require_database(admin=True)
    return (Neo4jStore(settings.neo4j_uri, settings.neo4j_user, settings.neo4j_password, settings.neo4j_database),
            PostgresStore(settings.postgres_admin_dsn))


def metadata_for(service: AuditService, dataset: str, corpus: str) -> tuple[dict, list, list, list]:
    graph = service.load(dataset, corpus)
    base = service.root / DATASET_SPECS[dataset]["relative"]
    manifest_raw = (base / "manifest.json").read_bytes()
    manifest_sha = _sha(manifest_raw)
    manifest = json.loads(manifest_raw)
    release = manifest.get("release_id") or "fb_" + manifest_sha[:24]
    key = f"{dataset}:{release}:{corpus}:{graph.graph_hash}"
    metadata = {
        "graph_key": key, "dataset": dataset, "release_id": release, "corpus": corpus,
        "graph_hash": graph.graph_hash, "node_count": len(graph.entities), "edge_count": len(graph.triples),
        "subjects": graph.subjects, "candidates": graph.candidates, "summary": graph.summary,
        "manifest_sha256": manifest_sha,
    }
    predictions = [{"target": target, "subject_type": graph.subjects[target], "methods": row["methods"]}
                   for target, row in graph.predictions.items()]
    return metadata, list(graph.entities.values()), graph.triples, predictions


def import_private_vault(settings: Settings, root: Path, dataset: str, metadata: dict) -> dict:
    if dataset == "fb15k_237":
        # Person IDs/MIDs/labels of the scientific corpus never enter the vault.
        return {"entities": 0, "aliases": 0}
    from company_x.generator import verify_source
    from company_x.validation import read_source
    source = root / "data/private" / dataset
    verify_source(source)
    private_manifest = _json(source / "graph_manifest.json")
    if private_manifest["release_id"] != metadata["release_id"]:
        raise ValueError("Private vault does not belong to the published release")
    public_manifest = root / DATASET_SPECS[dataset]["relative"] / "manifest.json"
    if _sha(public_manifest.read_bytes()) != private_manifest["demo_manifest_sha256"]:
        raise ValueError("Private/public graph manifest mismatch")
    alias_path = source / "vault/release_aliases.jsonl"
    expected = private_manifest["private_files"]["vault/release_aliases.jsonl"]["sha256"]
    if _sha(alias_path.read_bytes()) != expected:
        raise ValueError("Private alias file was modified")
    aliases = [json.loads(line) for line in alias_path.read_text(encoding="utf-8").splitlines()]
    tables = read_source(source / "source", _json(source / "source_config.json"))
    fields = {
        "employees": ("employee", "employee_id", ("full_name", "email", "phone", "address")),
        "customer_contacts": ("contact", "contact_id", ("full_name", "email", "phone")),
        "customers": ("customer", "customer_id", ("organization_name",)),
    }
    pii = [{"entity_type": kind, "source_id": row[key], "fields": {name: row[name] for name in names}}
           for table, (kind, key, names) in fields.items() for row in tables[table]]
    settings.require_database(vault=True)
    vault = PostgresStore(settings.postgres_vault_dsn, settings.vault_encryption_key)
    return vault.import_vault(dataset, metadata["release_id"], pii, aliases)


def import_datasets(settings: Settings, datasets: list[str], root: Path = ROOT) -> dict:
    source = AuditService(root=root)
    catalog = {row["id"]: row for row in source.datasets()["datasets"]}
    if any(dataset not in catalog for dataset in datasets):
        raise ValueError("Requested published dataset is unavailable")
    graph_store, postgres = stores(settings)
    report = {"datasets": [], "corpora": 0, "nodes": 0, "edges": 0, "vault_entities": 0, "release_aliases": 0}
    activate = []
    try:
        graph_store.init_schema()
        for dataset in datasets:
            vault_done = False
            for rate in catalog[dataset]["corpora"]:
                corpus = rate["id"]
                metadata, entities, triples, predictions = metadata_for(source, dataset, corpus)
                postgres.register_release(dataset, metadata["release_id"], metadata["manifest_sha256"])
                if not vault_done:
                    private_counts = import_private_vault(settings, root, dataset, metadata)
                    report["vault_entities"] += private_counts["entities"]
                    report["release_aliases"] += private_counts["aliases"]
                    vault_done = True
                print(f"Import {dataset}/{corpus}: {len(entities)} nodes, {len(triples)} edges", flush=True)
                graph_store.import_graph(metadata, entities, triples)
                postgres.put_corpus(metadata, predictions, activate=False)
                activate.append(metadata["graph_key"])
                report["corpora"] += 1
                report["nodes"] += len(entities)
                report["edges"] += len(triples)
            report["datasets"].append(dataset)
        # One SQL transaction flips all requested corpus pointers only after
        # Neo4j and the immutable public cache have both finished successfully.
        postgres.activate_corpora(activate)
        postgres.log_event("storage_import", counts={key: report[key] for key in
                            ("corpora", "nodes", "edges", "vault_entities", "release_aliases")})
        return report
    finally:
        graph_store.close()


def verify_datasets(settings: Settings, datasets: list[str], root: Path = ROOT) -> dict:
    from .runtime import create_database_service
    source = AuditService(root=root)
    runtime = create_database_service(settings, root=root)
    catalog = {row["id"]: row for row in source.datasets()["datasets"]}
    counts = {"datasets": len(datasets), "corpora": 0, "nodes": 0, "edges": 0, "predictions": 0}
    try:
        for dataset in datasets:
            if dataset not in catalog:
                raise ValueError("Requested dataset is unavailable")
            for rate in catalog[dataset]["corpora"]:
                corpus = rate["id"]
                before, after = source.load(dataset, corpus), runtime.load(dataset, corpus)
                for name in ("graph_hash", "entities", "subjects", "candidates", "predictions", "triples", "summary"):
                    if getattr(before, name) != getattr(after, name):
                        raise ValueError(f"Stored corpus differs from published files: {dataset}/{corpus}/{name}")
                counts["corpora"] += 1
                counts["nodes"] += len(after.entities)
                counts["edges"] += len(after.triples)
                counts["predictions"] += len(after.predictions)
                print(f"Verified {dataset}/{corpus}: exact graph, candidates and predictions", flush=True)
        runtime.public_store.log_event("storage_verify", counts=counts)
        return {"status": "passed", **counts}
    finally:
        runtime.close()

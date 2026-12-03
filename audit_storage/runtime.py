"""Audit reads graph from Neo4j and public cache from the restricted SQL role."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from audit_demo.service import AuditService, Corpus, CORPUS_LABELS, DATASET_SPECS, TYPE_LABELS, DataError, METHODS, ROOT
from .neo4j_store import Neo4jStore
from .postgres import PostgresStore, PostgresStorageError
from .settings import Settings


class DatabaseAuditService(AuditService):
    def __init__(self, graph_store: Neo4jStore, public_store: PostgresStore, root: Path | str = ROOT):
        super().__init__(root=root)
        self.graph_store = graph_store
        self.public_store = public_store
        self._database_graph = lru_cache(maxsize=3)(self._read_database_graph)

    def datasets(self) -> dict:
        try:
            available = self.public_store.list_corpora()
        except PostgresStorageError:
            raise DataError("Kho dữ liệu PostgreSQL chưa sẵn sàng.", 503) from None
        result = []
        for key, spec in DATASET_SPECS.items():
            if spec.get("retired"):
                continue
            rates = {row["corpus"] for row in available if row["dataset"] == key}
            corpora = [{"id": rate, "label": CORPUS_LABELS.get(rate, rate)}
                       for rate in spec["corpora"] if rate in rates]
            if corpora:
                result.append({"id": key, "label": spec["label"], "description": spec["description"],
                               "corpora": corpora,
                               "subject_types": [{"id": kind, "label": TYPE_LABELS[kind]} for kind in spec["types"]]})
        return {"datasets": result, "methods": [{"id": key, "label": label, "kind": kind} for key, label, kind in METHODS],
                "default_dataset": "fb15k_237", "storage_backend": "database"}

    def load(self, dataset: str, corpus: str) -> Corpus:
        self._spec(dataset, corpus)
        try:
            saved = self.public_store.get_corpus(dataset, corpus)
            metadata = saved["metadata"]
            # SQL checks its immutable cache digest on every read. Neo4j graphs
            # are content-addressed and validated on first use of a snapshot.
            graph_data = self._database_graph(metadata["graph_key"], metadata["graph_hash"])
            for key in ("dataset", "release_id", "corpus", "graph_hash", "node_count", "edge_count"):
                if graph_data["metadata"][key] != metadata[key]:
                    raise ValueError("Cross-database snapshot mismatch")
            if set(metadata["subjects"]) - set(graph_data["entities"]):
                raise ValueError("Missing graph subjects")
            for kind, pool in metadata["candidates"].items():
                if any(node not in graph_data["entities"]
                       or graph_data["entities"][node]["type"] != kind
                       or graph_data["entities"][node]["key_role"] != "identified" for node in pool):
                    raise ValueError("Candidate pool does not match the graph")
            return Corpus(dataset, corpus, graph_data["entities"], metadata["subjects"], metadata["candidates"],
                          {row["target"]: {"target": row["target"], "methods": row["methods"]}
                           for row in saved["predictions"]}, graph_data["neighbors"], graph_data["incident"],
                          graph_data["triples"], metadata["summary"], metadata["graph_hash"])
        except (RuntimeError, ValueError, KeyError, TypeError):
            raise DataError("Corpus trong database chưa sẵn sàng hoặc không khớp cache. Hãy kiểm tra storage import/verify.", 503) from None

    def _read_database_graph(self, key: str, graph_hash: str) -> dict:
        loaded = self.graph_store.read_graph(key)
        if loaded["metadata"]["graph_hash"] != graph_hash:
            raise ValueError("Graph hash mismatch")
        entities = {row["id"]: row for row in loaded["entities"]}
        neighbors = {node: set() for node in entities}
        incident = {node: [] for node in entities}
        for head, relation, tail in loaded["triples"]:
            triple = (head, relation, tail)
            neighbors[head].add(tail)
            neighbors[tail].add(head)
            incident[head].append(triple)
            if head != tail:
                incident[tail].append(triple)
        return {**loaded, "entities": entities, "neighbors": neighbors, "incident": incident}

    def record_event(self, action: str, *, context: dict | None = None, counts: dict | None = None,
                     outcome: str = "success") -> None:
        context = context or {}
        try:
            self.public_store.log_event(action, dataset=context.get("dataset"),
                                        corpus=context.get("corpus"), graph_hash=context.get("graph_hash"),
                                        outcome=outcome, counts=counts)
        except (RuntimeError, ValueError):
            raise DataError("Không ghi được audit log trong PostgreSQL.", 503) from None

    def storage_health(self) -> dict:
        postgres = self.public_store.health()
        neo4j = self.graph_store.health()
        return {"status": "ok" if postgres and neo4j else "unavailable", "mode": "database",
                "storage": {"neo4j": "connected" if neo4j else "unavailable",
                            "postgresql": "connected" if postgres else "unavailable"}}

    def close(self) -> None:
        self.graph_store.close()
        self.public_store.close()


def create_database_service(settings: Settings | None = None, root: Path | str = ROOT) -> DatabaseAuditService:
    settings = settings or Settings.from_env()
    settings.require_database()
    graph = Neo4jStore(settings.neo4j_uri, settings.neo4j_user, settings.neo4j_password, settings.neo4j_database)
    # Deliberately pass neither the vault DSN nor the decryption key.
    public = PostgresStore(settings.postgres_audit_dsn)
    return DatabaseAuditService(graph, public, root=root)

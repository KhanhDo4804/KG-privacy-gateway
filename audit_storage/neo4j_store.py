"""Versioned public graph snapshots in Neo4j.

Source UUIDs, vault mappings, answer keys and presentation annotations do not
belong in this store. Each corpus has its own graph_key, including isolated
registry nodes. Imports become readable only after their counts are verified.
"""
from __future__ import annotations

import hashlib
import json
import re
from urllib.parse import urlsplit

from neo4j import GraphDatabase
from neo4j.exceptions import DriverError, Neo4jError


_METADATA = ("graph_key", "dataset", "release_id", "corpus", "graph_hash", "node_count", "edge_count")
_NODE_FIELDS = {"id", "label", "type", "key_role"}
_OPAQUE_TYPES = {"employee", "person", "contact", "customer", "contract"}
_UUID = re.compile(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}\Z")
_HEX = re.compile(r"[0-9a-f]{64}\Z")

_SCHEMA = (
    "CREATE CONSTRAINT mach_graph_snapshot_key IF NOT EXISTS "
    "FOR (s:GraphSnapshot) REQUIRE s.key IS UNIQUE",
    "CREATE CONSTRAINT mach_release_entity_key IF NOT EXISTS "
    "FOR (n:ReleaseEntity) REQUIRE (n.graph_key, n.id) IS UNIQUE",
    "CREATE CONSTRAINT mach_fact_id IF NOT EXISTS "
    "FOR ()-[r:FACT]-() REQUIRE r.id IS UNIQUE",
    "CREATE INDEX mach_fact_graph_key IF NOT EXISTS FOR ()-[r:FACT]-() ON (r.graph_key)",
)


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _json(value) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                      allow_nan=False).encode("utf-8")


def _digests(entities: list[dict], triples: list[tuple]) -> tuple[str, str]:
    def digest(ordered_entities, ordered_triples):
        result = hashlib.sha256(b"mach-public-graph-v1\n")
        for row in ordered_entities:
            result.update(_json(["node", row]) + b"\n")
        for triple in ordered_triples:
            result.update(_json(["fact", triple]) + b"\n")
        return result.hexdigest()

    return (digest(sorted(entities, key=lambda row: row["id"]), sorted(triples)),
            digest(entities, triples))


def _prepare(metadata: dict, entities: list[dict], triples: list[tuple]) -> tuple[dict, list[dict], list[tuple], str, str]:
    _require(isinstance(metadata, dict) and all(key in metadata for key in _METADATA),
             "Graph metadata is incomplete.")
    public = {key: metadata[key] for key in _METADATA}
    for key in _METADATA[:-2]:
        _require(isinstance(public[key], str) and bool(public[key]) and len(public[key]) <= 512,
                 "Graph metadata contains an invalid identifier.")
    _require(_HEX.fullmatch(public["graph_hash"]) is not None, "Graph hash must be a SHA-256 digest.")
    _require(type(public["node_count"]) is int and public["node_count"] >= 0
             and type(public["edge_count"]) is int and public["edge_count"] >= 0,
             "Graph counts must be nonnegative integers.")
    _require(isinstance(entities, list) and isinstance(triples, list), "Graph records must be lists.")
    _require(len(entities) == public["node_count"] and len(triples) == public["edge_count"],
             "Graph record counts do not match metadata.")
    clean_entities, ids = [], set()
    for row in entities:
        _require(isinstance(row, dict) and set(row) == _NODE_FIELDS,
                 "Neo4j nodes accept only the four public entity fields.")
        _require(all(isinstance(row[key], str) and row[key] for key in _NODE_FIELDS),
                 "Public entity fields must be nonempty strings.")
        _require(row["id"] not in ids, "Public entity IDs must be unique.")
        _require(not row["id"].startswith("/m/") and not _UUID.fullmatch(row["id"])
                 and not _UUID.fullmatch(row["label"]), "Source identifiers cannot be graph node IDs or labels.")
        _require(not any(character in row["id"] for character in "\t\r\n"),
                 "Graph node IDs cannot contain TSV separators.")
        _require(row["key_role"] in {"identified", "masked", "value"}, "Unknown public key role.")
        _require(re.fullmatch(r"[a-z][a-z0-9_]*", row["type"]) is not None, "Unknown public entity type.")
        _require(row["type"] not in _OPAQUE_TYPES or row["label"] == row["id"],
                 "Person and protected business nodes must retain opaque display labels.")
        ids.add(row["id"])
        clean_entities.append({key: row[key] for key in ("id", "label", "type", "key_role")})
    # FB15k name/mapping merges can leave repeated published rows. Preserve
    # that bag and its order: relation-frequency scoring and the release hash
    # were computed from those exact rows, not from a deduplicated graph.
    clean_triples = []
    raw_hash = hashlib.sha256()
    for row in triples:
        _require(isinstance(row, (tuple, list)) and len(row) == 3
                 and all(isinstance(value, str) and value for value in row), "Invalid graph triple.")
        triple = tuple(row)
        _require(triple[0] in ids and triple[2] in ids, "A fact endpoint is missing from the public registry.")
        _require(not any(character in value for value in triple for character in "\t\r\n"),
                 "Graph triples cannot contain TSV separators.")
        clean_triples.append(triple)
        raw_hash.update(("\t".join(triple) + "\n").encode("utf-8"))
    _require(raw_hash.hexdigest() == public["graph_hash"], "Graph hash does not match the supplied facts.")
    content_digest, order_digest = _digests(clean_entities, clean_triples)
    return public, clean_entities, clean_triples, content_digest, order_digest


class Neo4jStore:
    """Read/write public snapshots; connection errors never echo credentials."""

    def __init__(self, uri: str, user: str, password: str, database: str = "neo4j"):
        parsed = urlsplit(uri)
        _require(parsed.scheme in {"bolt", "bolt+s", "bolt+ssc", "neo4j", "neo4j+s", "neo4j+ssc"}
                 and bool(parsed.hostname) and parsed.username is None and parsed.password is None,
                 "Use a Neo4j URI without embedded credentials.")
        _require(isinstance(user, str) and bool(user) and isinstance(password, str) and bool(password),
                 "Neo4j credentials are required.")
        _require(isinstance(database, str) and bool(database), "Neo4j database is required.")
        self.database = database
        try:
            self._driver = GraphDatabase.driver(uri, auth=(user, password), connection_timeout=10,
                                               max_transaction_retry_time=15, max_connection_pool_size=8)
        except Exception:
            raise RuntimeError("Cannot configure the Neo4j connection.") from None

    def _execute(self, callback, *args, write=False):
        try:
            with self._driver.session(database=self.database) as session:
                return (session.execute_write if write else session.execute_read)(callback, *args)
        except (DriverError, Neo4jError, OSError) as error:
            code = getattr(error, "code", "")
            suffix = f" ({code})" if isinstance(code, str) and re.fullmatch(r"Neo\.[A-Za-z0-9_.]+", code) else ""
            raise RuntimeError("Neo4j operation failed" + suffix + ". Check the configured connection and server.") from None

    def health(self) -> bool:
        try:
            # Health probes must not start the managed transaction retry loop
            # while a local server is still booting.
            with self._driver.session(database=self.database) as session:
                return bool(session.run("RETURN 1 AS ok").single()["ok"])
        except (DriverError, Neo4jError, OSError):
            return False

    def close(self) -> None:
        self._driver.close()

    def init_schema(self) -> None:
        for statement in _SCHEMA:
            self._execute(lambda tx, query: tx.run(query).consume(), statement, write=True)

    @staticmethod
    def _snapshot(tx, graph_key):
        row = tx.run("MATCH (s:GraphSnapshot {key: $key}) RETURN properties(s) AS snapshot",
                     key=graph_key).single()
        return dict(row["snapshot"]) if row else None

    @staticmethod
    def _counts(tx, graph_key):
        nodes = tx.run("MATCH (n:ReleaseEntity {graph_key: $key}) RETURN count(n) AS total",
                       key=graph_key).single()["total"]
        edges = tx.run("MATCH ()-[r:FACT {graph_key: $key}]->() RETURN count(r) AS total",
                       key=graph_key).single()["total"]
        return nodes, edges

    @staticmethod
    def _begin(tx, metadata, content_digest, order_digest):
        initial = {**metadata, "content_digest": content_digest, "order_digest": order_digest,
                   "schema_version": 1, "status": "loading"}
        row = tx.run("MERGE (s:GraphSnapshot {key: $key}) ON CREATE SET s += $initial "
                     "SET s.lock_version = coalesce(s.lock_version, 0) + 1 "
                     "RETURN properties(s) AS snapshot", key=metadata["graph_key"], initial=initial).single()
        existing = row["snapshot"]
        _require(all(existing.get(key) == value for key, value in initial.items() if key != "status"),
                 "An immutable Neo4j snapshot already has different content or metadata.")
        _require(existing.get("status") in {"loading", "ready"}, "Invalid graph snapshot state.")
        return existing["status"] == "ready"

    @staticmethod
    def _write_nodes(tx, graph_key, rows):
        result = tx.run("UNWIND $rows AS row "
                        "MERGE (n:ReleaseEntity {graph_key: $key, id: row.id}) "
                        "SET n.label = row.label, n.type = row.type, n.key_role = row.key_role, "
                        "n.ordinal = row.ordinal RETURN count(n) AS total", key=graph_key, rows=rows).single()
        return result["total"]

    @staticmethod
    def _write_edges(tx, graph_key, rows):
        result = tx.run("UNWIND $rows AS row "
                        "MATCH (h:ReleaseEntity {graph_key: $key, id: row.head}) "
                        "MATCH (t:ReleaseEntity {graph_key: $key, id: row.tail}) "
                        "MERGE (h)-[r:FACT {id: row.id}]->(t) "
                        "SET r.graph_key = $key, r.relation = row.relation, r.ordinal = row.ordinal "
                        "RETURN count(r) AS total", key=graph_key, rows=rows).single()
        return result["total"]

    @staticmethod
    def _finish(tx, metadata):
        nodes, edges = Neo4jStore._counts(tx, metadata["graph_key"])
        _require((nodes, edges) == (metadata["node_count"], metadata["edge_count"]),
                 "Neo4j import counts do not match the complete source snapshot.")
        tx.run("MATCH (s:GraphSnapshot {key: $key}) SET s.status = 'ready'",
               key=metadata["graph_key"]).consume()

    def import_graph(self, metadata: dict, entities: list[dict], triples: list[tuple], batch_size: int = 2000) -> dict:
        _require(type(batch_size) is int and 1 <= batch_size <= 10000, "Invalid graph import batch size.")
        public, nodes, facts, content_digest, order_digest = _prepare(metadata, entities, triples)
        ready = self._execute(self._begin, public, content_digest, order_digest, write=True)
        if ready:
            self.read_graph(public["graph_key"])
        else:
            for offset in range(0, len(nodes), batch_size):
                rows = [{**node, "ordinal": i} for i, node in
                        enumerate(nodes[offset:offset + batch_size], offset)]
                processed = self._execute(self._write_nodes, public["graph_key"], rows, write=True)
                _require(processed == len(rows), "Neo4j did not import every registry node.")
            for offset in range(0, len(facts), batch_size):
                rows = []
                for ordinal, triple in enumerate(facts[offset:offset + batch_size], offset):
                    identifier = hashlib.sha256(_json([public["graph_key"], ordinal, *triple])).hexdigest()
                    rows.append({"head": triple[0], "relation": triple[1], "tail": triple[2],
                                 "id": identifier, "ordinal": ordinal})
                processed = self._execute(self._write_edges, public["graph_key"], rows, write=True)
                _require(processed == len(rows), "Neo4j did not import every graph fact.")
            self._execute(self._finish, public, write=True)
        return {"graph_key": public["graph_key"], "nodes": len(nodes), "edges": len(facts), "reused": ready}

    @staticmethod
    def _read(tx, graph_key):
        snapshot = Neo4jStore._snapshot(tx, graph_key)
        if snapshot is None or snapshot.get("status") != "ready":
            raise KeyError("Graph snapshot is not ready or does not exist.")
        _require(snapshot.get("schema_version") == 1, "Unsupported Neo4j graph snapshot version.")
        entities = [{"id": row["id"], "label": row["label"], "type": row["type"], "key_role": row["key_role"]}
                    for row in tx.run("MATCH (n:ReleaseEntity {graph_key: $key}) "
                                      "RETURN n.id AS id, n.label AS label, n.type AS type, "
                                      "n.key_role AS key_role ORDER BY n.ordinal", key=graph_key)]
        triples = [(row["head"], row["relation"], row["tail"])
                   for row in tx.run("MATCH (h:ReleaseEntity {graph_key: $key})-[r:FACT {graph_key: $key}]->"
                                     "(t:ReleaseEntity {graph_key: $key}) "
                                     "RETURN h.id AS head, r.relation AS relation, t.id AS tail "
                                     "ORDER BY r.ordinal", key=graph_key)]
        return snapshot, entities, triples

    def read_graph(self, graph_key: str) -> dict:
        _require(isinstance(graph_key, str) and bool(graph_key), "Graph key is required.")
        snapshot, entities, triples = self._execute(self._read, graph_key)
        metadata = {key: snapshot[key] for key in _METADATA}
        _, _, _, content_digest, order_digest = _prepare(metadata, entities, triples)
        _require(content_digest == snapshot.get("content_digest") and order_digest == snapshot.get("order_digest"),
                 "Stored graph content no longer matches its immutable snapshot digest.")
        return {"metadata": {**metadata, "content_digest": content_digest}, "entities": entities, "triples": triples}

    def list_graphs(self) -> list[dict]:
        def read(tx):
            result = []
            for row in tx.run("MATCH (s:GraphSnapshot {status: 'ready', schema_version: 1}) "
                              "RETURN properties(s) AS snapshot ORDER BY s.dataset, s.corpus, s.key"):
                snapshot = row["snapshot"]
                result.append({key: snapshot[key] for key in _METADATA})
            return result
        return self._execute(read)

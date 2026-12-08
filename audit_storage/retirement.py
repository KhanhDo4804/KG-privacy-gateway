"""Offline removal of retired Company X snapshots from the local demo stores."""
from __future__ import annotations

import os
from urllib.parse import urlsplit

from psycopg.conninfo import conninfo_to_dict

from .importer import stores
from .local import NEO_PORT, PG_PORT
from .settings import Settings


RETIRED_DATASETS = ("company_x", "company_x_workflow_v2")
LOOPBACK = frozenset({"localhost", "127.0.0.1", "::1"})


def _require_local(settings: Settings) -> None:
    postgres = conninfo_to_dict(settings.postgres_admin_dsn)
    neo4j = urlsplit(settings.neo4j_uri)
    pg_hostaddr = postgres.get("hostaddr") or os.environ.get("PGHOSTADDR")
    if (postgres.get("host") not in LOOPBACK
            or (pg_hostaddr and pg_hostaddr not in LOOPBACK)
            or postgres.get("port") != str(PG_PORT)
            or postgres.get("dbname") != "datn_demo"
            or neo4j.scheme not in {"bolt", "bolt+s", "bolt+ssc"}
            or neo4j.hostname not in LOOPBACK or neo4j.port != NEO_PORT
            or settings.neo4j_database != "neo4j"):
        raise ValueError("Snapshot retirement requires the project-local demo databases.")


def _postgres_snapshots(store, confirm: bool) -> dict[str, int]:
    with store._connect() as connection:
        query = "SELECT graph_key FROM app.corpora WHERE dataset = ANY(%s) ORDER BY graph_key"
        if confirm:
            query += " FOR UPDATE"
        keys = [row["graph_key"] for row in connection.execute(query, (list(RETIRED_DATASETS),))]

        counts = {}
        for table in ("active_corpora", "predictions", "corpora"):
            source = f"FROM app.{table} WHERE graph_key = ANY(%s)"
            if confirm:
                counts[table] = connection.execute("DELETE " + source, (keys,)).rowcount
            else:
                row = connection.execute("SELECT count(*) AS total " + source, (keys,)).fetchone()
                counts[table] = row["total"]
        return counts


def _neo4j_snapshots(tx, confirm: bool) -> dict[str, int]:
    keys = [row["key"] for row in tx.run(
        "MATCH (s:GraphSnapshot) WHERE s.dataset IN $datasets RETURN s.key AS key",
        datasets=list(RETIRED_DATASETS),
    )]

    scopes = {
        "edges": ("MATCH (head:ReleaseEntity)-[fact:FACT]->(tail:ReleaseEntity) "
                  "WHERE fact.graph_key IN $keys AND head.graph_key = fact.graph_key "
                  "AND tail.graph_key = fact.graph_key", "fact"),
        "nodes": ("MATCH (node:ReleaseEntity) WHERE node.graph_key IN $keys", "node"),
        "snapshots": ("MATCH (snapshot:GraphSnapshot) WHERE snapshot.key IN $keys", "snapshot"),
    }
    if not keys:
        return dict.fromkeys(scopes, 0)

    # Refuse before touching either DB if an edge crosses snapshot ownership.
    foreign = tx.run(
        "MATCH (node:ReleaseEntity)-[fact]-(other) WHERE node.graph_key IN $keys "
        "AND NOT coalesce(type(fact) = 'FACT' AND other:ReleaseEntity "
        "AND fact.graph_key = node.graph_key AND other.graph_key = node.graph_key, false) "
        "RETURN count(fact) AS total", keys=keys,
    ).single()["total"]
    misplaced = tx.run(
        "MATCH (head)-[fact:FACT]->(tail) WHERE fact.graph_key IN $keys "
        "AND NOT coalesce(head:ReleaseEntity AND tail:ReleaseEntity "
        "AND head.graph_key = fact.graph_key AND tail.graph_key = fact.graph_key, false) "
        "RETURN count(fact) AS total", keys=keys,
    ).single()["total"]
    snapshot_links = tx.run(
        "MATCH (snapshot:GraphSnapshot)--() WHERE snapshot.key IN $keys "
        "RETURN count(*) AS total", keys=keys,
    ).single()["total"]
    if foreign or misplaced or snapshot_links:
        raise ValueError("Retired snapshots contain relationships outside the expected ownership boundary.")

    counts = {}
    for name, (match, variable) in scopes.items():
        if confirm:
            # A plain DELETE also rolls back if a concurrent write attached a relationship.
            counters = tx.run(f"{match} DELETE {variable}", keys=keys).consume().counters
            counts[name] = counters.relationships_deleted if name == "edges" else counters.nodes_deleted
        else:
            counts[name] = tx.run(f"{match} RETURN count({variable}) AS total", keys=keys).single()["total"]
    return counts


def purge_company_x(settings: Settings, *, confirm: bool = False) -> dict:
    _require_local(settings)
    graph, postgres = stores(settings)
    try:
        neo4j_counts = graph._execute(_neo4j_snapshots, False)
        # Remove active cache pointers first. If Neo4j fails, rerunning can
        # still find its retired snapshots without the SQL metadata.
        postgres_counts = _postgres_snapshots(postgres, confirm)
        if confirm:
            neo4j_counts = graph._execute(_neo4j_snapshots, True, write=True)
        return {"status": "purged" if confirm else "dry_run", "datasets": list(RETIRED_DATASETS),
                "postgresql": postgres_counts, "neo4j": neo4j_counts}
    finally:
        graph.close()

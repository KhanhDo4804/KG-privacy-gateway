"""Nạp và đối chiếu dữ liệu Công ty Minh Hòa v3 trong vùng lưu trữ cục bộ."""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5
import sys
from urllib.parse import urlsplit

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo
from psycopg.types.json import Jsonb

from audit_storage.local import NEO_PORT, PG_PORT
from audit_storage.neo4j_store import Neo4jStore
from audit_storage.postgres import PostgresStore
from audit_storage.settings import Settings
from .v3_dataset import DEFAULT_OUTPUT, EXPOSURE_LEVELS, RELEASE_LEVELS, graph_key, load_dataset
from .v3_validation import validate_dataset
from .v3_graphs import identity_rows


DATABASE = "datn_v3"
SCHEMA = Path(__file__).with_name("v3_schema.sql")
DATABASE_LOCK = 424218061
LOOPBACK = {"localhost", "127.0.0.1", "::1"}
SENSITIVE_ATTRIBUTES = ("salary_band", "medical_condition", "treatment", "disability_status")


@dataclass(frozen=True)
class Snapshot:
    schema: str
    variant: str
    artifact_sha256: str
    metadata: dict
    nodes: list[dict]
    triples: list[tuple[str, str, str]]

    def postgres_row(self) -> dict:
        return {
            "corpus" if self.schema == "release" else "exposure": self.variant,
            "graph_key": self.metadata["graph_key"],
            "graph_sha256": self.metadata["graph_hash"],
            "artifact_sha256": self.artifact_sha256,
            "node_count": self.metadata["node_count"],
            "edge_count": self.metadata["edge_count"],
        }


def _local_dsn(settings: Settings) -> str:
    settings.require_database(admin=True)
    options = conninfo_to_dict(settings.postgres_admin_dsn)
    hostaddr = options.get("hostaddr") or os.getenv("PGHOSTADDR")
    neo4j = urlsplit(settings.neo4j_uri)
    if (
        options.get("dbname") != "datn_demo"
        or options.get("host") not in LOOPBACK
        or (hostaddr and hostaddr not in LOOPBACK)
        or options.get("port") != str(PG_PORT)
        or neo4j.scheme not in {"bolt", "bolt+s", "bolt+ssc"}
        or neo4j.hostname not in LOOPBACK
        or neo4j.port != NEO_PORT
        or settings.neo4j_database != "neo4j"
    ):
        raise ValueError("Kho v3 yêu cầu PostgreSQL và Neo4j cục bộ của dự án.")
    return make_conninfo(settings.postgres_admin_dsn, dbname=DATABASE)


def _ensure_database(settings: Settings) -> None:
    with psycopg.connect(settings.postgres_admin_dsn, autocommit=True, connect_timeout=5) as connection:
        connection.execute("SELECT pg_advisory_lock(%s)", (DATABASE_LOCK,))
        row = connection.execute(
            "SELECT pg_get_userbyid(datdba) = current_user FROM pg_database WHERE datname = %s",
            (DATABASE,),
        ).fetchone()
        name = sql.Identifier(DATABASE)
        if row is None:
            connection.execute(sql.SQL("CREATE DATABASE {} TEMPLATE template0").format(name))
        elif not row[0]:
            raise ValueError("PostgreSQL v3 phải thuộc tài khoản quản trị dự án.")
        connection.execute(sql.SQL("REVOKE ALL ON DATABASE {} FROM PUBLIC").format(name))


def _verify_permissions(connection, settings: Settings) -> None:
    audit_user = conninfo_to_dict(settings.postgres_audit_dsn).get("user")
    if not audit_user:
        raise ValueError("Cần định danh vai trò web để kiểm tra quyền kho v3.")
    audit_connect, public_connect = connection.execute(
        """SELECT has_database_privilege(%s, current_database(), 'CONNECT'),
                  EXISTS (SELECT 1 FROM pg_database AS db,
                          aclexplode(coalesce(db.datacl, acldefault('d', db.datdba))) AS acl
                          WHERE db.datname = current_database()
                            AND acl.grantee = 0 AND acl.privilege_type = 'CONNECT')""",
        (audit_user,),
    ).fetchone()
    if audit_connect or public_connect:
        raise ValueError("Vai trò web và PUBLIC phải bị chặn kết nối kho v3.")


def _dataset(folder: Path) -> tuple[str, dict, dict]:
    manifest_bytes = (folder / "manifest.json").read_bytes()
    validate_dataset(folder, reproduce=True)
    manifest, artifacts = load_dataset(folder)
    if manifest != json.loads(manifest_bytes):
        raise ValueError("Manifest đã thay đổi trong khi xác minh đầu vào.")
    return hashlib.sha256(manifest_bytes).hexdigest(), manifest, artifacts


def _snapshots(version_id: str, manifest: dict, artifacts: dict) -> list[Snapshot]:
    names = [f"release/{level}.json" for level in RELEASE_LEVELS]
    names.extend(f"public_web/{exposure}.json" for exposure in EXPOSURE_LEVELS)
    result = []
    dataset = manifest["dataset"]
    for name in names:
        schema, filename = name.split("/", 1)
        variant = Path(filename).stem
        nodes = artifacts[name]["nodes"]
        triples = [tuple(triple) for triple in artifacts[name]["triples"]]
        triple_bytes = "".join("\t".join(triple) + "\n" for triple in triples).encode("utf-8")
        metadata = {
            "graph_key": graph_key(manifest["seed"], version_id, schema, variant),
            "dataset": dataset,
            "release_id": version_id,
            "corpus": f"public_{variant}" if schema == "public_web" else variant,
            "graph_hash": hashlib.sha256(triple_bytes).hexdigest(),
            "node_count": len(nodes),
            "edge_count": len(triples),
        }
        result.append(Snapshot(schema, variant, manifest["files"][name]["sha256"], metadata, nodes, triples))
    return result


def _source_rows(source: dict) -> dict[str, list[dict]]:
    def node_record(node):
        return {"entity_id": node["id"], "entity_type": node["type"], "label": node["label"]}

    def records(key, identifier, omit=()):
        excluded = {"id", *omit}
        return [{identifier: row["id"], "attributes": {k: v for k, v in row.items() if k not in excluded}}
                for row in source[key]]

    return {
        "directory.entities": [node_record(row) for row in source["entities"]
                               if row["type"] not in SENSITIVE_ATTRIBUTES],
        "directory.employees": records("employees", "employee_id", SENSITIVE_ATTRIBUTES),
        "directory.projects": records("projects", "project_id"),
        "directory.outsiders": records("outsiders", "outsider_id"),
        "directory.hierarchy": [{"head_id": head, "relation": relation, "tail_id": tail}
                                for head, relation, tail in source["hierarchy_triples"]],
        "hr_private.value_entities": [node_record(row) for row in source["entities"]
                                      if row["type"] in SENSITIVE_ATTRIBUTES],
        "hr_private.employee_attributes": [
            {"employee_id": row["id"], **{key: row[key] for key in SENSITIVE_ATTRIBUTES}}
            for row in source["employees"]
        ],
        "hr_private.payroll": [{**row, "month": str(row["month"])} for row in source["payroll"]],
    }


def _tables(version_id: str, manifest: dict, artifacts: dict, snapshots: list[Snapshot]) -> dict[str, list[dict]]:
    def ordered_rows(name):
        return [{"ordinal": ordinal, **row} for ordinal, row in enumerate(artifacts[name])]

    rows = {
        "release.versions": [{"seed": manifest["seed"], "manifest": manifest}],
        **_source_rows(artifacts["source.json"]),
        "release.graphs": [snap.postgres_row() for snap in snapshots if snap.schema == "release"],
        "public_web.graphs": [snap.postgres_row() for snap in snapshots if snap.schema == "public_web"],
        "public_web.entity_aliases": ordered_rows("public_web/entity_aliases.json"),
        "evaluation.public_identity": artifacts["evaluation/public_identity.json"],
        "evaluation.label_errors": artifacts["evaluation/label_errors.json"],
        "policy.versions": [{"definition": artifacts["policy/policy.json"]}],
    }
    return {table: [{**row, "version_id": version_id} for row in records] for table, records in rows.items()}


def _insert_tables(connection, tables: dict[str, list[dict]]) -> None:
    for table, records in tables.items():
        if not records:
            continue
        columns = tuple(records[0])
        statement = sql.SQL("COPY {} ({}) FROM STDIN").format(
            sql.Identifier(*table.split(".")), sql.SQL(", ").join(map(sql.Identifier, columns)),
        )
        with connection.cursor().copy(statement) as writer:
            for row in records:
                writer.write_row(tuple(Jsonb(row[key]) if isinstance(row[key], dict) else row[key] for key in columns))


def _check_tables(connection, version_id: str, tables: dict[str, list[dict]]) -> None:
    def canonical(row):
        return json.dumps(row, sort_keys=True, ensure_ascii=False, separators=(",", ":"))

    for table, records in tables.items():
        if not records:
            extra = connection.execute(sql.SQL("SELECT 1 FROM {} WHERE version_id = %s LIMIT 1").format(
                sql.Identifier(*table.split("."))), (version_id,)).fetchone()
            if extra:
                raise ValueError(f"Dữ liệu PostgreSQL khác bản sinh trong bảng {table}.")
            continue
        columns = tuple(records[0])
        stored = connection.execute(sql.SQL("SELECT {} FROM {} WHERE version_id = %s").format(
            sql.SQL(", ").join(map(sql.Identifier, columns)), sql.Identifier(*table.split(".")),
        ), (version_id,))
        expected = sorted(canonical(tuple(row[key] for key in columns)) for row in records)
        actual = sorted(canonical(row) for row in stored)
        if expected != actual:
            raise ValueError(f"Dữ liệu PostgreSQL khác bản sinh trong bảng {table}.")


def _check_graphs(store: Neo4jStore, snapshots: list[Snapshot]) -> None:
    for snapshot in snapshots:
        key = snapshot.metadata["graph_key"]
        stored = store.read_graph(key)
        if (any(stored["metadata"].get(field) != value for field, value in snapshot.metadata.items())
                or stored["entities"] != snapshot.nodes or stored["triples"] != snapshot.triples):
            raise ValueError("Snapshot Neo4j khác bản sinh đã kiểm tra.")


def _vault_directory(settings: Settings, version: str, manifest: dict, source: dict, *, verify: bool):
    dataset = manifest["dataset"]
    people = {row["id"]: row for row in source["employees"]}
    vault = PostgresStore(settings.postgres_vault_dsn, settings.vault_encryption_key)
    entities, aliases = [], []
    for row in identity_rows(source, manifest["seed"]):
        person = people[row["employee_id"]]
        source_id = str(uuid5(NAMESPACE_URL, f"{dataset}/{version}/{person['id']}"))
        fields = {key: person[key] for key in ("full_name", "email")}
        entities.append({"entity_type": "employee", "source_id": source_id, "fields": fields})
        aliases.append({"entity_type": "employee", "source_id": source_id, "identified_key": row["masked_key"]})
    if not verify:
        PostgresStore(settings.postgres_admin_dsn).register_release(dataset, version, version)
        return vault.import_vault(dataset, version, entities, aliases)["aliases"]
    with vault._connect() as connection:
        aliases_found = {(str(row["source_id"]), row["identified_key"]) for row in connection.execute(
            "SELECT source_id, identified_key FROM vault.release_aliases WHERE dataset=%s AND release_id=%s "
            "AND entity_type='employee'", (dataset, version))}
    if aliases_found != {(row["source_id"], row["identified_key"]) for row in aliases}:
        raise ValueError("Alias trong vault khác bản phát hành.")
    return len(aliases_found)


def _run(folder: Path, *, verify: bool, settings: Settings) -> dict:
    dsn = _local_dsn(settings)
    settings.require_database(vault=True)
    version_id, manifest, artifacts = _dataset(folder)
    snapshots = _snapshots(version_id, manifest, artifacts)
    tables = _tables(version_id, manifest, artifacts, snapshots)
    if not verify:
        _ensure_database(settings)

    store = Neo4jStore(settings.neo4j_uri, settings.neo4j_user, settings.neo4j_password, settings.neo4j_database)
    try:
        with psycopg.connect(dsn, connect_timeout=5) as connection:
            if verify:
                connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            else:
                connection.execute("SELECT pg_advisory_xact_lock(%s)", (DATABASE_LOCK,))
            _verify_permissions(connection, settings)
            if not verify:
                connection.execute(SCHEMA.read_text(encoding="utf-8"))
            exists = connection.execute("SELECT 1 FROM release.versions WHERE version_id = %s", (version_id,)).fetchone()
            if verify and not exists:
                raise ValueError("Phiên bản v3 chưa được nạp.")
            if not exists:
                _insert_tables(connection, tables)
                store.init_schema()
                for snapshot in snapshots:
                    store.import_graph(snapshot.metadata, snapshot.nodes, snapshot.triples)
            # PostgreSQL exposes the version only after Neo4j has been checked.
            # On failure, Neo4j's immutable snapshots allow a later retry.
            _check_tables(connection, version_id, tables)
            _check_graphs(store, snapshots)
            vault_aliases = _vault_directory(settings, version_id, manifest, artifacts["source.json"], verify=verify)
    finally:
        store.close()

    graph_counts = {"release": {}, "public_web": {}}
    for snapshot in snapshots:
        graph_counts[snapshot.schema][snapshot.variant] = {"nodes": len(snapshot.nodes), "edges": len(snapshot.triples)}
    return {
        "status": "verified" if verify else "imported",
        "database": DATABASE,
        "seed": manifest["seed"],
        "version_id": version_id,
        "reused": bool(exists),
        "postgresql_rows": {name: len(records) for name, records in tables.items()},
        "neo4j": graph_counts,
        "vault_aliases": vault_aliases,
        "web_access": "denied",
    }


def import_data(folder: Path, settings: Settings | None = None) -> dict:
    return _run(Path(folder), verify=False, settings=settings or Settings.from_env())


def verify_data(folder: Path, settings: Settings | None = None) -> dict:
    return _run(Path(folder), verify=True, settings=settings or Settings.from_env())


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("import", "verify"))
    parser.add_argument("--data", type=Path, default=DEFAULT_OUTPUT / "4242")
    args = parser.parse_args(argv)
    try:
        result = (import_data if args.command == "import" else verify_data)(args.data)
    except Exception as error:
        print(json.dumps({"status": "failed", "error_type": type(error).__name__,
                          "message": "Kiểm tra cấu hình và dữ liệu v3. Thông tin xác thực và dữ liệu riêng không được in."},
                         ensure_ascii=False))
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())

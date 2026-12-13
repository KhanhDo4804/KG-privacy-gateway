"""Public corpus caches, encrypted PII vault and restricted audit events.

Use the public audit DSN in the web runtime. The separate vault DSN and key are
for authorized offline import / future Gateway code, never the Audit risk engine.
"""
from __future__ import annotations

from contextlib import contextmanager
import hashlib
import json
import math
from pathlib import Path
import re
import secrets
from uuid import UUID, uuid4

from cryptography.fernet import Fernet, InvalidToken
import psycopg
from psycopg import sql
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb


class PostgresStorageError(RuntimeError):
    """A deliberately redacted storage or integrity failure."""


PRIVATE_KEYS = frozenset({
    "truth", "evaluation", "source_id", "source_table", "source_field", "pii_fields",
    "pii_ciphertext", "answer_key", "answer_keys", "identity_map", "full_name", "email",
    "phone", "address", "organization_name", "before_triple", "before_triples",
    "password", "api_key", "token", "dsn", "database_url", "neo4j_password",
    "postgres_admin_dsn", "postgres_audit_dsn", "postgres_vault_dsn", "vault_encryption_key",
})
ACTIONS = frozenset({
    "audit_view", "explorer_view", "csv_export", "datasets_view", "cases_view", "identity_reveal",
    "storage_import", "storage_verify", "storage_migrate", "vault_import", "vault_read",
    "session_alias_create", "session_alias_resolve",
})
COUNT_KEYS = frozenset({
    "rows", "subjects", "nodes", "edges", "candidate_count", "anchors", "datasets",
    "corpora", "entities", "aliases", "sessions", "records", "items", "returned",
    "filtered", "answered", "abstained", "status_code", "duration_ms", "imported",
    "skipped", "predictions", "vault_entities", "release_aliases", "session_aliases",
    "releases", "bytes", "hits", "results", "written", "checked", "cached_predictions",
})
PII_FIELDS = {
    "employee": frozenset({"full_name", "email", "phone", "address"}),
    "contact": frozenset({"full_name", "email", "phone", "address"}),
    "customer": frozenset({"organization_name"}),
}


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _text(value, context: str, limit: int = 512) -> str:
    _require(isinstance(value, str) and bool(value.strip()) and len(value) <= limit and "\x00" not in value,
             f"Invalid {context}.")
    return value


def _identifier(value, context: str) -> str:
    _text(value, context, 512)
    _require(re.fullmatch(r"[A-Za-z0-9_.:-]+", value) is not None, f"Invalid {context}.")
    return value


def _sha(value, context: str) -> str:
    _require(isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None,
             f"Invalid {context}.")
    return value


def _uuid(value, context: str) -> UUID:
    try:
        parsed = UUID(str(value))
    except (ValueError, TypeError, AttributeError):
        raise ValueError(f"Invalid {context}.") from None
    _require(str(parsed) == str(value), f"Invalid {context}.")
    return parsed


def _canonical(value) -> bytes:
    try:
        return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                          allow_nan=False).encode("utf-8")
    except (TypeError, ValueError):
        raise ValueError("Storage payload must contain finite JSON values.") from None


def _public(value) -> None:
    if isinstance(value, dict):
        _require(all(isinstance(key, str) for key in value), "Public JSON keys must be strings.")
        _require(not ({key.casefold() for key in value} & PRIVATE_KEYS), "Private fields cannot be stored in public corpus data.")
        for item in value.values():
            _public(item)
    elif isinstance(value, list):
        for item in value:
            _public(item)
    elif isinstance(value, float):
        _require(math.isfinite(value), "Public data contains a non-finite number.")
    else:
        _require(value is None or isinstance(value, (str, bool, int)), "Public corpus data must use JSON types only.")


def _validate_metadata(metadata: dict, predictions: list[dict]) -> tuple[dict, list[dict], str]:
    _require(isinstance(metadata, dict), "Corpus metadata must be an object.")
    required = {"graph_key", "dataset", "release_id", "corpus", "graph_hash", "node_count",
                "edge_count", "subjects", "candidates", "summary"}
    _require(required <= set(metadata), "Corpus metadata is incomplete.")
    for key in ("graph_key", "dataset", "release_id", "corpus"):
        _identifier(metadata[key], key)
    _sha(metadata["graph_hash"], "graph hash")
    for key in ("node_count", "edge_count"):
        _require(type(metadata[key]) is int and metadata[key] >= 0, f"Invalid {key}.")
    subjects, candidates = metadata["subjects"], metadata["candidates"]
    _require(isinstance(subjects, dict) and isinstance(candidates, dict), "Invalid subject registries.")
    candidate_sets = {}
    for kind, pool in candidates.items():
        _identifier(kind, "subject type")
        _require(isinstance(pool, list) and all(isinstance(node, str) and node for node in pool)
                 and len(pool) == len(set(pool)), "Invalid candidate pool.")
        candidate_sets[kind] = set(pool)
    for target, kind in subjects.items():
        _text(target, "target")
        _require(kind in candidates, "Subject type has no candidate registry.")
    _require(isinstance(predictions, list), "Predictions must be a list.")
    rows, seen = [], set()
    for row in predictions:
        _require(isinstance(row, dict)
                 and set(row) <= {"target", "subject_type", "methods", "corpus"},
                 "Invalid public prediction record.")
        target = row.get("target")
        _require(target in subjects and target not in seen, "Prediction target is missing or duplicated.")
        kind = subjects[target]
        _require(row.get("subject_type", kind) == kind, "Prediction subject type mismatch.")
        _require(row.get("corpus", metadata["corpus"]) == metadata["corpus"], "Prediction corpus mismatch.")
        _require(isinstance(row.get("methods"), dict) and bool(row["methods"]), "Prediction methods are missing.")
        for result in row["methods"].values():
            _require(isinstance(result, dict), "Invalid prediction method result.")
            guess = result.get("prediction")
            _require(guess is None or isinstance(guess, str) and guess in candidate_sets[kind], "Prediction crosses candidate types.")
            ranking = result.get("ranking", [])
            _require(isinstance(ranking, list), "Invalid prediction ranking.")
            _require(all(isinstance(item, dict) and isinstance(item.get("candidate"), str)
                         and item["candidate"] in candidate_sets[kind]
                         for item in ranking), "Ranking crosses candidate types.")
        rows.append({"target": target, "subject_type": kind, "methods": row["methods"]})
        seen.add(target)
    _require(seen == set(subjects), "Predictions must cover the complete subject registry.")
    rows.sort(key=lambda row: row["target"])
    _public(metadata)
    _public(rows)
    # JSON round trip detaches mutable caller-owned structures and normalizes
    # PostgreSQL JSON comparisons without retaining an answer-bearing object.
    clean_metadata = json.loads(_canonical(metadata))
    clean_rows = json.loads(_canonical(rows))
    digest = hashlib.sha256(_canonical({"metadata": clean_metadata, "predictions": clean_rows})).hexdigest()
    return clean_metadata, clean_rows, digest


class PostgresStore:
    def __init__(self, dsn: str, encryption_key: str | None = None):
        _require(isinstance(dsn, str) and bool(dsn), "A PostgreSQL connection is required.")
        self._dsn = dsn
        self._cipher = None
        if encryption_key is not None:
            try:
                self._cipher = Fernet(encryption_key.encode("ascii"))
            except (ValueError, UnicodeError, TypeError):
                raise ValueError("Invalid vault encryption key.") from None

    @contextmanager
    def _connect(self):
        try:
            with psycopg.connect(self._dsn, connect_timeout=5, row_factory=dict_row) as connection:
                yield connection
        except psycopg.Error:
            raise PostgresStorageError("PostgreSQL operation failed; check connectivity, permissions and schema.") from None

    def health(self) -> bool:
        try:
            with self._connect() as connection:
                return connection.execute("SELECT 1 AS value").fetchone()["value"] == 1
        except PostgresStorageError:
            return False

    def close(self) -> None:
        """Connections are deliberately scoped to a completed transaction."""

    def migrate(self, audit_user: str = "mach_audit", vault_user: str = "mach_vault") -> None:
        for role in (audit_user, vault_user):
            _require(isinstance(role, str) and re.fullmatch(r"[a-z_][a-z0-9_]{0,62}", role) is not None,
                     "Invalid PostgreSQL role name.")
        _require(audit_user != vault_user, "Audit and vault must use different roles.")
        migrations = sorted(Path(__file__).with_name("migrations").glob("*.sql"))
        with self._connect() as connection:
            roles = {row["rolname"] for row in connection.execute(
                "SELECT rolname FROM pg_roles WHERE rolname IN (%s, %s)", (audit_user, vault_user))}
            _require(roles == {audit_user, vault_user}, "Create dedicated audit and vault roles before migration.")
            for migration in migrations:
                connection.execute(migration.read_text(encoding="utf-8"))
            audit, vault = sql.Identifier(audit_user), sql.Identifier(vault_user)
            connection.execute(sql.SQL("REVOKE ALL ON SCHEMA vault FROM {}").format(audit))
            connection.execute(sql.SQL("REVOKE ALL ON ALL TABLES IN SCHEMA vault FROM {}").format(audit))
            # Older installations keep their snapshots. Retire the runtime roles' access on upgrade.
            if connection.execute("SELECT to_regnamespace('knowledge') IS NOT NULL AS present").fetchone()["present"]:
                connection.execute(sql.SQL("REVOKE ALL ON SCHEMA knowledge FROM {}, {}").format(audit, vault))
                connection.execute(sql.SQL("REVOKE ALL ON ALL TABLES IN SCHEMA knowledge FROM {}, {}").format(audit, vault))
            connection.execute(sql.SQL("GRANT USAGE ON SCHEMA app TO {}").format(audit))
            connection.execute(sql.SQL("GRANT SELECT ON app.releases, app.corpora, app.active_corpora, app.predictions TO {}").format(audit))
            connection.execute(sql.SQL("GRANT INSERT ON app.audit_log TO {}").format(audit))
            connection.execute(sql.SQL("GRANT SELECT, INSERT, UPDATE ON app.v3_project TO {}").format(audit))
            connection.execute(sql.SQL("GRANT SELECT, INSERT ON app.v3_project_log, app.v3_grid_cache TO {}").format(audit))
            connection.execute(sql.SQL("GRANT SELECT, INSERT ON app.v31_grid_cache TO {}").format(audit))
            connection.execute(sql.SQL("GRANT USAGE ON SCHEMA vault, app TO {}").format(vault))
            connection.execute(sql.SQL("GRANT SELECT, INSERT, UPDATE ON vault.pii_entities, vault.release_aliases, vault.session_aliases TO {}").format(vault))
            connection.execute(sql.SQL("GRANT SELECT ON app.releases TO {}").format(vault))
            connection.execute(sql.SQL("GRANT INSERT ON app.audit_log TO {}").format(vault))

    def register_release(self, dataset: str, release_id: str, manifest_sha256: str) -> None:
        _identifier(dataset, "dataset")
        _identifier(release_id, "release ID")
        _sha(manifest_sha256, "release manifest hash")
        with self._connect() as connection:
            connection.execute("INSERT INTO app.releases(dataset, release_id, manifest_sha256) VALUES (%s,%s,%s) ON CONFLICT DO NOTHING",
                               (dataset, release_id, manifest_sha256))
            stored = connection.execute("SELECT manifest_sha256 FROM app.releases WHERE dataset=%s AND release_id=%s FOR UPDATE",
                                        (dataset, release_id)).fetchone()
            if not stored or stored["manifest_sha256"] != manifest_sha256:
                raise PostgresStorageError("Release identity already exists with different content.")

    def put_corpus(self, metadata: dict, predictions: list[dict], activate: bool = True) -> None:
        metadata, rows, digest = _validate_metadata(metadata, predictions)
        key = metadata["graph_key"]
        with self._connect() as connection:
            connection.execute("INSERT INTO app.corpora(graph_key,dataset,release_id,corpus,graph_hash,node_count,edge_count,metadata,content_sha256) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                               (key, metadata["dataset"], metadata["release_id"], metadata["corpus"],
                                metadata["graph_hash"], metadata["node_count"], metadata["edge_count"], Jsonb(metadata), digest))
            stored = connection.execute("SELECT content_sha256 FROM app.corpora WHERE graph_key=%s FOR UPDATE", (key,)).fetchone()
            if not stored or stored["content_sha256"] != digest:
                raise PostgresStorageError("Corpus snapshot already exists with different content.")
            existing = connection.execute("SELECT target, subject_type, methods FROM app.predictions WHERE graph_key=%s ORDER BY target", (key,)).fetchall()
            if existing:
                if existing != rows:
                    raise PostgresStorageError("Stored prediction cache does not match the immutable snapshot.")
            elif rows:
                with connection.cursor() as cursor:
                    cursor.executemany("INSERT INTO app.predictions(graph_key,target,subject_type,methods) VALUES (%s,%s,%s,%s)",
                                       [(key, row["target"], row["subject_type"], Jsonb(row["methods"])) for row in rows])
            if activate:
                self._activate(connection, [key])

    @staticmethod
    def _activate(connection, graph_keys: list[str]) -> None:
        for key in graph_keys:
            row = connection.execute("SELECT dataset,corpus FROM app.corpora WHERE graph_key=%s", (key,)).fetchone()
            if row is None:
                raise PostgresStorageError("Cannot activate an unknown corpus snapshot.")
            connection.execute("INSERT INTO app.active_corpora(dataset,corpus,graph_key) VALUES (%s,%s,%s) ON CONFLICT(dataset,corpus) DO UPDATE SET graph_key=EXCLUDED.graph_key, activated_at=clock_timestamp()",
                               (row["dataset"], row["corpus"], key))

    def activate_corpora(self, graph_keys: list[str]) -> None:
        _require(isinstance(graph_keys, list) and len(graph_keys) == len(set(graph_keys)), "Invalid activation list.")
        for key in graph_keys:
            _identifier(key, "graph key")
        with self._connect() as connection:
            self._activate(connection, graph_keys)

    def list_corpora(self) -> list[dict]:
        with self._connect() as connection:
            rows = connection.execute("SELECT c.metadata FROM app.active_corpora a JOIN app.corpora c USING(graph_key) ORDER BY a.dataset,a.corpus").fetchall()
            return [row["metadata"] for row in rows]

    def get_corpus(self, dataset: str, corpus: str) -> dict:
        _identifier(dataset, "dataset")
        _identifier(corpus, "corpus")
        with self._connect() as connection:
            row = connection.execute("SELECT c.graph_key,c.metadata,c.content_sha256 FROM app.active_corpora a JOIN app.corpora c USING(graph_key) WHERE a.dataset=%s AND a.corpus=%s", (dataset, corpus)).fetchone()
            if row is None:
                raise PostgresStorageError("Corpus has not been imported or activated.")
            predictions = connection.execute("SELECT target,subject_type,methods FROM app.predictions WHERE graph_key=%s ORDER BY target", (row["graph_key"],)).fetchall()
            digest = hashlib.sha256(_canonical({"metadata": row["metadata"], "predictions": predictions})).hexdigest()
            if digest != row["content_sha256"]:
                raise PostgresStorageError("Stored corpus cache failed its content-integrity check.")
            return {"metadata": row["metadata"], "predictions": predictions}

    @staticmethod
    def _validate_event(action, dataset=None, release_id=None, corpus=None,
                        graph_hash=None, outcome="success", counts=None, session_id=None):
        _require(isinstance(action, str) and action in ACTIONS, "Unsupported audit action.")
        _require(isinstance(outcome, str) and outcome in {"success", "error", "denied", "not_found"}, "Invalid audit outcome.")
        for value, label in ((dataset, "dataset"), (release_id, "release ID"), (corpus, "corpus")):
            if value is not None:
                _identifier(value, label)
        if graph_hash is not None:
            _sha(graph_hash, "graph hash")
        counts = {} if counts is None else counts
        _require(isinstance(counts, dict) and set(counts) <= COUNT_KEYS,
                 "Audit logs accept approved aggregate counters only.")
        _require(all(type(value) is int and 0 <= value <= 2**63 - 1 for value in counts.values()),
                 "Audit counters must be nonnegative integers.")
        session = _uuid(session_id, "session ID") if session_id is not None else None
        return counts, session

    @staticmethod
    def _insert_event(connection, action, dataset=None, release_id=None, corpus=None,
                      graph_hash=None, outcome="success", counts=None, session_id=None) -> str:
        counts, session = PostgresStore._validate_event(action, dataset, release_id, corpus,
                                                       graph_hash, outcome, counts, session_id)
        event = uuid4()
        connection.execute("INSERT INTO app.audit_log(event_id,action,dataset,release_id,corpus,graph_hash,session_id,outcome,counts) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                           (event, action, dataset, release_id, corpus, graph_hash, session, outcome, Jsonb(counts)))
        return str(event)

    def log_event(self, action, dataset=None, release_id=None, corpus=None, graph_hash=None,
                  outcome="success", counts=None, session_id=None) -> str:
        self._validate_event(action, dataset, release_id, corpus, graph_hash, outcome, counts, session_id)
        with self._connect() as connection:
            return self._insert_event(connection, action, dataset, release_id, corpus,
                                      graph_hash, outcome, counts, session_id)

    def _vault_cipher(self) -> Fernet:
        if self._cipher is None:
            raise PostgresStorageError("Vault operations require a separately configured encryption key.")
        return self._cipher

    def _decrypt(self, raw) -> dict:
        try:
            return json.loads(self._vault_cipher().decrypt(bytes(raw)))
        except (InvalidToken, ValueError, TypeError):
            raise PostgresStorageError("Vault ciphertext cannot be authenticated with the configured key.") from None

    def import_vault(self, dataset: str, release_id: str, pii_entities: list[dict], aliases: list[dict]) -> dict:
        _identifier(dataset, "dataset")
        _identifier(release_id, "release ID")
        cipher = self._vault_cipher()
        _require(isinstance(pii_entities, list) and isinstance(aliases, list), "Invalid vault input.")
        entities, mapping, seen_entities, seen_alias_sources, seen_codes = [], [], set(), set(), set()
        for row in pii_entities:
            _require(isinstance(row, dict) and set(row) == {"entity_type", "source_id", "fields"}, "Invalid private PII record.")
            kind = row["entity_type"]
            source = _uuid(row["source_id"], "source ID")
            fields = row["fields"]
            _require(kind in PII_FIELDS and isinstance(fields, dict) and fields
                     and set(fields) <= PII_FIELDS[kind], "Invalid PII field inventory.")
            _require(all(isinstance(value, str) and value for value in fields.values()), "PII fields must be nonempty strings.")
            key = (kind, source)
            _require(key not in seen_entities, "Duplicate PII entity.")
            seen_entities.add(key)
            entities.append((kind, source, json.loads(_canonical(fields))))
        for row in aliases:
            _require(isinstance(row, dict) and set(row) == {"entity_type", "source_id", "identified_key"}, "Invalid release alias record.")
            kind = _identifier(row["entity_type"], "entity type")
            source = _uuid(row["source_id"], "source ID")
            code = _text(row["identified_key"], "identified key")
            _require(not code.startswith(("EMP_M_", "CON_M_", "MASK_")), "Masked answer keys cannot be imported into the vault mapping.")
            _require((kind, source) not in seen_alias_sources and code not in seen_codes, "Duplicate release alias.")
            seen_alias_sources.add((kind, source))
            seen_codes.add(code)
            mapping.append((kind, source, code))
        _require(seen_entities <= seen_alias_sources, "Each PII entity requires an identified alias.")
        with self._connect() as connection:
            for kind, source, fields in entities:
                existing = connection.execute("SELECT pii_ciphertext FROM vault.pii_entities WHERE dataset=%s AND release_id=%s AND entity_type=%s AND source_id=%s FOR UPDATE", (dataset, release_id, kind, source)).fetchone()
                if existing is not None:
                    if self._decrypt(existing["pii_ciphertext"]) != fields:
                        raise PostgresStorageError("PII entity already exists with different content; use a new release.")
                else:
                    encrypted = cipher.encrypt(_canonical(fields))
                    connection.execute("INSERT INTO vault.pii_entities(dataset,release_id,entity_type,source_id,pii_ciphertext) VALUES (%s,%s,%s,%s,%s)", (dataset, release_id, kind, source, encrypted))
            for kind, source, code in mapping:
                connection.execute("INSERT INTO vault.release_aliases(dataset,release_id,entity_type,source_id,identified_key) VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING", (dataset, release_id, kind, source, code))
                existing = connection.execute("SELECT identified_key FROM vault.release_aliases WHERE dataset=%s AND release_id=%s AND entity_type=%s AND source_id=%s", (dataset, release_id, kind, source)).fetchone()
                if existing is None or existing["identified_key"] != code:
                    raise PostgresStorageError("Source alias already exists with different content; use a new release.")
            self._insert_event(connection, "vault_import", dataset, release_id,
                               counts={"vault_entities": len(entities), "release_aliases": len(mapping)})
        return {"entities": len(entities), "aliases": len(mapping)}

    def get_pii(self, dataset: str, release_id: str, entity_type: str, source_id: str,
                session_id: str | None = None) -> dict | None:
        _identifier(dataset, "dataset")
        _identifier(release_id, "release ID")
        _identifier(entity_type, "entity type")
        source = _uuid(source_id, "source ID")
        with self._connect() as connection:
            row = connection.execute("SELECT pii_ciphertext FROM vault.pii_entities WHERE dataset=%s AND release_id=%s AND entity_type=%s AND source_id=%s", (dataset, release_id, entity_type, source)).fetchone()
            fields = self._decrypt(row["pii_ciphertext"]) if row else None
            self._insert_event(connection, "vault_read", dataset, release_id,
                               outcome="success" if row else "not_found", counts={"entities": int(bool(row))},
                               session_id=session_id)
            return fields

    def session_alias(self, session_id: str, dataset: str, release_id: str, entity_type: str,
                      source_id: str, source_field: str, ttl_seconds: int = 3600) -> str:
        session = _uuid(session_id, "session ID")
        _identifier(dataset, "dataset")
        _identifier(release_id, "release ID")
        _identifier(entity_type, "entity type")
        source = _uuid(source_id, "source ID")
        _require(type(ttl_seconds) is int and 1 <= ttl_seconds <= 86400, "Session TTL must be 1 to 86400 seconds.")
        _require(entity_type in PII_FIELDS and isinstance(source_field, str)
                 and source_field in PII_FIELDS[entity_type], "Invalid session PII field.")
        with self._connect() as connection:
            pii = connection.execute("SELECT pii_ciphertext FROM vault.pii_entities WHERE dataset=%s AND release_id=%s AND entity_type=%s AND source_id=%s FOR UPDATE", (dataset, release_id, entity_type, source)).fetchone()
            if pii is None or source_field not in self._decrypt(pii["pii_ciphertext"]):
                raise PostgresStorageError("Session alias refers to an unavailable PII field.")
            key = (session, dataset, release_id, entity_type, source, source_field)
            existing = connection.execute("SELECT alias,expires_at>clock_timestamp() AS valid FROM vault.session_aliases WHERE session_id=%s AND dataset=%s AND release_id=%s AND entity_type=%s AND source_id=%s AND source_field=%s FOR UPDATE", key).fetchone()
            if existing and existing["valid"]:
                return existing["alias"]
            alias = "PII_" + secrets.token_urlsafe(18)
            connection.execute("INSERT INTO vault.session_aliases(session_id,dataset,release_id,entity_type,source_id,source_field,alias,expires_at) VALUES (%s,%s,%s,%s,%s,%s,%s,clock_timestamp() + %s * interval '1 second') ON CONFLICT(session_id,dataset,release_id,entity_type,source_id,source_field) DO UPDATE SET alias=EXCLUDED.alias,created_at=clock_timestamp(),expires_at=EXCLUDED.expires_at",
                               (*key, alias, ttl_seconds))
            self._insert_event(connection, "session_alias_create", dataset, release_id,
                               counts={"session_aliases": 1}, session_id=str(session))
            return alias

    def resolve_session_alias(self, session_id: str, alias: str) -> dict | None:
        session = _uuid(session_id, "session ID")
        _text(alias, "session alias", 128)
        with self._connect() as connection:
            row = connection.execute("SELECT a.dataset,a.release_id,a.entity_type,a.source_id,a.source_field,p.pii_ciphertext FROM vault.session_aliases a JOIN vault.pii_entities p USING(dataset,release_id,entity_type,source_id) WHERE a.session_id=%s AND a.alias=%s AND a.expires_at>clock_timestamp()", (session, alias)).fetchone()
            result = None
            if row:
                fields = self._decrypt(row["pii_ciphertext"])
                result = {"entity_type": row["entity_type"], "source_id": str(row["source_id"]),
                          "source_field": row["source_field"], "value": fields[row["source_field"]]}
            self._insert_event(connection, "session_alias_resolve", row["dataset"] if row else None,
                               row["release_id"] if row else None, outcome="success" if row else "not_found",
                               counts={"session_aliases": int(bool(row))}, session_id=str(session))
            return result

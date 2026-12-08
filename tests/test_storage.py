"""Storage boundaries plus opt-in tests against the real local databases.

Run the integration section after setup/migration with STORAGE_INTEGRATION=1.
It creates unique, test-owned namespaces and never drops a database or schema.
"""
from __future__ import annotations

import copy
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

from audit_storage.settings import Settings


ROOT = Path(__file__).resolve().parents[1]
T = "EMP_M_0000000000000001"
A = "EMP_I_0000000000000002"
B = "EMP_I_0000000000000003"  # An isolated candidate must remain in the graph.
X = "PRJ_0000000000000004"
Y = "VAL_0000000000000005"
PRIVATE_MARKER = "PRIVATE_STORAGE_PERSON_MARKER"


def fixture(namespace: str, corpus: str = "15") -> tuple[dict, list[dict], list[tuple], list[dict]]:
    entities = [
        {"id": T, "label": T, "type": "employee", "key_role": "masked"},
        {"id": A, "label": A, "type": "employee", "key_role": "identified"},
        {"id": B, "label": B, "type": "employee", "key_role": "identified"},
        {"id": X, "label": "Shared project", "type": "project", "key_role": "identified"},
        {"id": Y, "label": "Money:VND:20000000", "type": "money", "key_role": "value"},
    ]
    triples = [(T, "monthly_salary", Y), (T, "works_on_project", X), (A, "leads_project", X)]
    if corpus == "00":
        triples = [(T, "monthly_salary", Y), (A, "works_on_project", X), (A, "leads_project", X)]
    raw = "".join("\t".join(triple) + "\n" for triple in triples).encode("utf-8")
    graph_hash = hashlib.sha256(raw).hexdigest()
    public = {"entities": entities, "triples": triples,
              "subjects": [{"masked_key": T, "subject_type": "employee"}],
              "candidates": {"employee": [A, B]}}
    from risk_engine.scoring import predict_corpus
    predictions, _ = predict_corpus(public, 4242, corpus)
    predictions = [{key: row[key] for key in ("target", "subject_type", "methods")}
                   for row in predictions]
    methods = {method: {"hits": 0, "rho": 0.0, "precision": None}
               for method in predictions[0]["methods"]}
    metadata = {
        "graph_key": f"storage_test:{namespace}:{corpus}:{graph_hash[:16]}",
        "dataset": f"storage_test_{namespace}", "release_id": f"release_test_{namespace}",
        "corpus": corpus, "graph_hash": graph_hash,
        "node_count": len(entities), "edge_count": len(triples),
        "subjects": {T: "employee"}, "candidates": {"employee": [A, B]},
        "summary": {"dataset": f"storage_test_{namespace}", "corpus": corpus, "graph_sha256": graph_hash,
                    "by_subject_type": {"employee": {"subjects": 1, "candidate_count": 2,
                                                       "methods": methods}}},
    }
    return metadata, entities, triples, predictions


class StorageConfiguration(unittest.TestCase):
    def test_explicit_config_has_files_default_and_rejects_unknown_backend(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "storage.env"
            with patch.dict(os.environ, {}, clear=True):
                self.assertEqual(Settings.from_env(path).backend, "files")
                path.write_text("AUDIT_STORAGE_BACKEND=other\n", encoding="utf-8")
                with self.assertRaises(ValueError):
                    Settings.from_env(path)

    def test_database_requires_credentials_instead_of_silent_file_fallback(self):
        configured = Settings(backend="database")
        with self.assertRaises(ValueError):
            configured.require_database()

    def test_settings_description_never_displays_credentials_or_key(self):
        secrets = ["NEO4J_SECRET_MARKER", "PG_ADMIN_SECRET_MARKER", "PG_READER_SECRET_MARKER",
                   "PG_VAULT_SECRET_MARKER", "FERNET_KEY_SECRET_MARKER"]
        configured = Settings(backend="database", neo4j_password=secrets[0],
                              postgres_admin_dsn=f"postgresql://u:{secrets[1]}@localhost/demo",
                              postgres_audit_dsn=f"postgresql://u:{secrets[2]}@localhost/demo",
                              postgres_vault_dsn=f"postgresql://u:{secrets[3]}@localhost/demo",
                              vault_encryption_key=secrets[4])
        visible = repr(configured) + json.dumps(configured.safe_description())
        for secret in secrets:
            self.assertNotIn(secret, visible)

    def test_diagnostic_uri_drops_accidental_embedded_credentials_and_query(self):
        configured = Settings(neo4j_uri="bolt://user:URI_SECRET_MARKER@127.0.0.1:17687/path?token=QUERY_SECRET_MARKER")
        description = configured.safe_description()
        self.assertEqual(description["neo4j_uri"], "bolt://127.0.0.1:17687")
        self.assertNotIn("SECRET_MARKER", json.dumps(description))


class StorageInputBoundaries(unittest.TestCase):
    def test_audit_log_rejects_private_or_arbitrary_metadata_before_connecting(self):
        from audit_storage.postgres import PostgresStore
        store = PostgresStore("postgresql://unused:unused@127.0.0.1:9/unused")
        for counts in ({"email": "private@example.invalid"}, {"q": PRIVATE_MARKER},
                       {"subjects": -1}, {"subjects": True}):
            with self.subTest(counts=list(counts)):
                with self.assertRaises(ValueError):
                    store.log_event("audit_view", counts=counts)
        with self.assertRaises(ValueError):
            store.log_event(PRIVATE_MARKER, counts={})

    def test_public_cache_rejects_answer_keys_and_per_subject_evaluation(self):
        from audit_storage.postgres import PostgresStore
        store = PostgresStore("postgresql://unused:unused@127.0.0.1:9/unused")
        metadata, _, _, predictions = fixture("private_cache")
        with self.assertRaises(ValueError):
            store.put_corpus({**metadata, "answer_keys": {T: A}}, predictions)
        private = copy.deepcopy(predictions)
        private[0]["methods"]["resource_allocation"]["evaluation"] = {"hit": True}
        with self.assertRaises(ValueError):
            store.put_corpus(metadata, private)

    def test_vault_mapping_rejects_a_masked_answer_key(self):
        from cryptography.fernet import Fernet
        from audit_storage.postgres import PostgresStore
        store = PostgresStore("postgresql://unused:unused@127.0.0.1:9/unused",
                              Fernet.generate_key().decode())
        source_id = str(uuid4())
        with self.assertRaises(ValueError):
            store.import_vault("storage_test", "release_test", [],
                               [{"entity_type": "employee", "source_id": source_id, "identified_key": T}])

    def test_graph_rejects_private_entity_fields_and_wrong_hash_before_writing(self):
        from audit_storage.neo4j_store import Neo4jStore
        metadata, entities, triples, _ = fixture("input_validation")
        graph = Neo4jStore("bolt://127.0.0.1:9", "neo4j", "unused")
        try:
            bad_entities = copy.deepcopy(entities)
            bad_entities[0]["source_id"] = str(uuid4())
            with self.assertRaises(ValueError):
                graph.import_graph(metadata, bad_entities, triples)
            wrong = {**metadata, "graph_hash": "0" * 64}
            with self.assertRaises(ValueError):
                graph.import_graph(wrong, entities, triples)
        finally:
            graph.close()


@contextmanager
def forbid_dataset_files():
    """A database-backed request must not consult any public/private data file."""
    original = Path.open

    def guarded(path, *args, **kwargs):
        parts = [part.casefold() for part in Path(path).parts]
        if any(parts[i:i + 2] in (["data", "private"], ["data", "demo"])
               for i in range(len(parts) - 1)):
            raise AssertionError("Database runtime attempted to read dataset files")
        return original(path, *args, **kwargs)

    with patch.object(Path, "open", guarded):
        yield


@unittest.skipUnless(os.environ.get("STORAGE_INTEGRATION") == "1",
                     "Set STORAGE_INTEGRATION=1 after local storage setup")
class LiveStorage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import psycopg
        from audit_storage.postgres import PostgresStore
        from audit_storage.neo4j_store import Neo4jStore
        cls.settings = Settings.from_env()
        cls.settings.backend = "database"
        cls.settings.require_database(admin=True, vault=True)
        cls.psycopg = psycopg
        cls.admin = PostgresStore(cls.settings.postgres_admin_dsn, cls.settings.vault_encryption_key)
        cls.vault = PostgresStore(cls.settings.postgres_vault_dsn, cls.settings.vault_encryption_key)
        cls.reader = PostgresStore(cls.settings.postgres_audit_dsn)
        cls.graph = Neo4jStore(cls.settings.neo4j_uri, cls.settings.neo4j_user,
                              cls.settings.neo4j_password, cls.settings.neo4j_database)
        cls.namespace = uuid4().hex
        cls.metadata, cls.entities, cls.triples, cls.predictions = fixture(cls.namespace)
        cls.dataset = cls.metadata["dataset"]
        cls.release = cls.metadata["release_id"]
        cls.graph_keys = []
        cls.source_id = str(uuid4())
        cls.session_id = str(uuid4())
        cls.session_ids = [cls.session_id]
        cls.pii = {"full_name": PRIVATE_MARKER, "email": "person@example.invalid",
                   "phone": "0123456789", "address": "PRIVATE_TEST_ADDRESS"}
        cls.admin.register_release(cls.dataset, cls.release, "a" * 64)
        for corpus in ("15", "00"):
            metadata, entities, triples, predictions = fixture(cls.namespace, corpus)
            cls.graph_keys.append(metadata["graph_key"])
            cls.graph.import_graph(metadata, entities, triples, batch_size=2)
            cls.admin.put_corpus(metadata, predictions, activate=True)
        cls.vault.import_vault(cls.dataset, cls.release,
                               [{"entity_type": "employee", "source_id": cls.source_id, "fields": cls.pii}],
                               [{"entity_type": "employee", "source_id": cls.source_id, "identified_key": A}])

    @classmethod
    def tearDownClass(cls):
        # Every delete is constrained to the UUID namespace this class created.
        # Other releases and all source/cached files remain untouched.
        try:
            with cls.psycopg.connect(cls.settings.postgres_admin_dsn) as conn:
                for table in ("vault.session_aliases", "vault.release_aliases", "vault.pii_entities"):
                    conn.execute(f"DELETE FROM {table} WHERE dataset=%s AND release_id=%s", (cls.dataset, cls.release))
                conn.execute("DELETE FROM app.active_corpora WHERE dataset=%s", (cls.dataset,))
                conn.execute("DELETE FROM app.predictions WHERE graph_key=ANY(%s)", (cls.graph_keys,))
                conn.execute("DELETE FROM app.corpora WHERE dataset=%s AND release_id=%s", (cls.dataset, cls.release))
                conn.execute("DELETE FROM app.audit_log WHERE dataset=%s OR session_id=ANY(%s::uuid[])",
                             (cls.dataset, cls.session_ids))
                conn.execute("DELETE FROM app.releases WHERE dataset=%s AND release_id=%s", (cls.dataset, cls.release))
            from neo4j import GraphDatabase
            with GraphDatabase.driver(cls.settings.neo4j_uri,
                                      auth=(cls.settings.neo4j_user, cls.settings.neo4j_password)) as driver:
                for key in cls.graph_keys:
                    with driver.session(database=cls.settings.neo4j_database) as session:
                        session.run("MATCH (n:ReleaseEntity {graph_key:$key}) DETACH DELETE n", key=key).consume()
                        session.run("MATCH (s:GraphSnapshot {key:$key}) DELETE s", key=key).consume()
        finally:
            cls.graph.close()

    def test_graph_import_is_idempotent_and_preserves_all_facts_and_isolated_nodes(self):
        result = self.graph.import_graph(self.metadata, self.entities, self.triples, batch_size=2)
        self.assertTrue(result["reused"])
        stored = self.graph.read_graph(self.metadata["graph_key"])
        self.assertEqual(stored["entities"], self.entities)
        self.assertEqual([tuple(row) for row in stored["triples"]], self.triples)
        self.assertIn(B, {row["id"] for row in stored["entities"]})
        with self.assertRaises(ValueError):
            self.graph.import_graph({**self.metadata, "node_count": 100}, self.entities, self.triples)

    def test_graph_preserves_repeated_triple_rows_and_their_original_order(self):
        # Mapping in FB15k can produce identical rows. They are still input
        # records of the saved corpus; graph storage must not deduplicate them.
        triples = [self.triples[0], self.triples[1], self.triples[2], self.triples[1]]
        raw = "".join("\t".join(triple) + "\n" for triple in triples).encode("utf-8")
        metadata = {**self.metadata, "graph_key": self.metadata["graph_key"] + ":repeated",
                    "corpus": "repeated", "edge_count": len(triples),
                    "graph_hash": hashlib.sha256(raw).hexdigest()}
        self.graph_keys.append(metadata["graph_key"])
        self.graph.import_graph(metadata, self.entities, triples, batch_size=2)
        again = self.graph.import_graph(metadata, self.entities, triples, batch_size=2)
        self.assertTrue(again["reused"])
        loaded = self.graph.read_graph(metadata["graph_key"])
        self.assertEqual([tuple(row) for row in loaded["triples"]], triples)
        self.assertEqual(loaded["triples"].count(self.triples[1]), 2)
        self.assertEqual(loaded["metadata"]["edge_count"], 4)

    def test_corpus_namespaces_and_postgres_predictions_remain_distinct(self):
        zero_metadata, _, zero_triples, _ = fixture(self.namespace, "00")
        zero = self.graph.read_graph(zero_metadata["graph_key"])
        self.assertNotEqual(self.metadata["graph_key"], zero_metadata["graph_key"])
        self.assertEqual([tuple(row) for row in zero["triples"]], zero_triples)
        loaded = self.reader.get_corpus(self.dataset, "15")
        self.assertEqual(loaded["metadata"], self.metadata)
        self.assertEqual(loaded["predictions"], self.predictions)
        self.admin.put_corpus(self.metadata, self.predictions, activate=True)
        altered = copy.deepcopy(self.predictions)
        altered[0]["methods"]["resource_allocation"]["prediction"] = B
        with self.assertRaises((ValueError, RuntimeError)):
            self.admin.put_corpus(self.metadata, altered)

    def test_vault_encrypts_pii_at_rest_and_roundtrips_without_masked_answer_mapping(self):
        restored = self.vault.get_pii(self.dataset, self.release, "employee", self.source_id)
        self.assertEqual(restored, self.pii)
        with self.psycopg.connect(self.settings.postgres_admin_dsn) as conn:
            row = conn.execute("SELECT pii_ciphertext FROM vault.pii_entities WHERE dataset=%s AND release_id=%s "
                               "AND entity_type=%s AND source_id=%s", (self.dataset, self.release, "employee", self.source_id)).fetchone()
            self.assertNotIn(PRIVATE_MARKER.encode(), bytes(row[0]))
            aliases = conn.execute("SELECT identified_key FROM vault.release_aliases WHERE dataset=%s AND release_id=%s",
                                   (self.dataset, self.release)).fetchall()
            self.assertEqual(aliases, [(A,)])
            columns = {row[0] for row in conn.execute("SELECT column_name FROM information_schema.columns "
                                                    "WHERE table_schema='vault' AND table_name='release_aliases'")}
            self.assertFalse(columns & {"masked_key", "truth", "answer_key"})

    def test_tampered_ciphertext_is_rejected_without_disclosing_pii(self):
        from audit_storage.postgres import PostgresStorageError
        where = (self.dataset, self.release, "employee", self.source_id)
        with self.psycopg.connect(self.settings.postgres_admin_dsn) as conn:
            original = conn.execute("SELECT pii_ciphertext FROM vault.pii_entities WHERE dataset=%s "
                                    "AND release_id=%s AND entity_type=%s AND source_id=%s", where).fetchone()[0]
            conn.execute("UPDATE vault.pii_entities SET pii_ciphertext=%s WHERE dataset=%s "
                         "AND release_id=%s AND entity_type=%s AND source_id=%s", (b"invalid-ciphertext", *where))
        try:
            with self.assertRaises(PostgresStorageError) as captured:
                self.vault.get_pii(*where)
            self.assertNotIn(PRIVATE_MARKER, str(captured.exception))
            self.assertNotIn(self.settings.vault_encryption_key, str(captured.exception))
        finally:
            with self.psycopg.connect(self.settings.postgres_admin_dsn) as conn:
                conn.execute("UPDATE vault.pii_entities SET pii_ciphertext=%s WHERE dataset=%s "
                             "AND release_id=%s AND entity_type=%s AND source_id=%s", (original, *where))

    def test_runtime_role_cannot_read_vault_or_rewrite_audit_log(self):
        for statement in ("SELECT * FROM vault.pii_entities", "SELECT * FROM vault.release_aliases",
                          "UPDATE app.audit_log SET outcome='error' WHERE dataset='does_not_exist'"):
            with self.subTest(statement=statement.split()[0:3]):
                with self.assertRaises(self.psycopg.errors.InsufficientPrivilege):
                    with self.psycopg.connect(self.settings.postgres_audit_dsn) as conn:
                        conn.execute(statement)
        event = self.reader.log_event("audit_view", dataset=self.dataset, release_id=self.release,
                                     corpus="15", graph_hash=self.metadata["graph_hash"], counts={"subjects": 1})
        self.assertIsInstance(event, str)

    def test_session_alias_is_stable_field_scoped_and_expires(self):
        arguments = (self.session_id, self.dataset, self.release, "employee", self.source_id)
        first = self.vault.session_alias(*arguments, "full_name", ttl_seconds=60)
        self.assertEqual(first, self.vault.session_alias(*arguments, "full_name", ttl_seconds=60))
        email = self.vault.session_alias(*arguments, "email", ttl_seconds=60)
        self.assertNotEqual(first, email)
        self.assertEqual(self.vault.resolve_session_alias(self.session_id, first)["value"], PRIVATE_MARKER)
        other_session = str(uuid4())
        self.session_ids.append(other_session)
        self.assertIsNone(self.vault.resolve_session_alias(other_session, first))
        with self.psycopg.connect(self.settings.postgres_admin_dsn) as conn:
            conn.execute("UPDATE vault.session_aliases SET created_at=now()-interval '2 minutes', "
                         "expires_at=now()-interval '1 minute' WHERE session_id=%s AND alias=%s",
                         (self.session_id, first))
        self.assertIsNone(self.vault.resolve_session_alias(self.session_id, first))

    def test_audit_log_records_only_safe_metadata(self):
        self.reader.log_event("audit_view", dataset=self.dataset, release_id=self.release,
                              corpus="15", graph_hash=self.metadata["graph_hash"], counts={"subjects": 1})
        self.reader.log_event("identity_reveal", dataset=self.dataset, release_id=self.release,
                              corpus="15", graph_hash=self.metadata["graph_hash"], counts={"subjects": 1, "nodes": 2})
        with self.psycopg.connect(self.settings.postgres_admin_dsn) as conn:
            rows = conn.execute("SELECT row_to_json(entry) FROM app.audit_log entry WHERE dataset=%s",
                                (self.dataset,)).fetchall()
        self.assertTrue(rows)
        self.assertTrue(any(row[0]["action"] == "identity_reveal" for row in rows))
        text = json.dumps([row[0] for row in rows], default=str)
        self.assertNotIn(PRIVATE_MARKER, text)
        self.assertNotIn(self.pii["email"], text)
        self.assertNotIn(self.pii["address"], text)
        self.assertNotIn(self.settings.vault_encryption_key, text)

    def test_database_api_reads_real_stores_without_dataset_files(self):
        from fastapi.testclient import TestClient
        from audit_demo.app import create_app
        from audit_demo.service import DATASET_SPECS
        from audit_storage.runtime import create_database_service
        spec = {"label": "Storage test", "description": "Temporary fixture", "types": ("employee",),
                "corpora": ("00", "15"), "relative": "data/demo/does-not-exist"}
        with tempfile.TemporaryDirectory() as directory:
            service = create_database_service(settings=self.settings, root=Path(directory))
            try:
                with patch.dict(DATASET_SPECS, {self.dataset: spec}), forbid_dataset_files(), \
                        TestClient(create_app(service=service, web_dir=Path(directory) / "no_build")) as client:
                    response = client.get("/api/audit", params={"dataset": self.dataset, "corpus": "15",
                                          "method": "resource_allocation", "subject_type": "employee",
                                          "q": PRIVATE_MARKER})
                    self.assertEqual(response.status_code, 200, response.text)
                    self.assertEqual(response.json()["total"], 0)
                    response = client.get("/api/explorer", params={"dataset": self.dataset, "corpus": "15",
                                          "method": "resource_allocation", "target": T})
                    self.assertEqual(response.status_code, 200, response.text)
                    data = response.json()
                    self.assertEqual(data["selected_candidate"], A)
                    self.assertEqual(data["evidence"]["anchors"][0]["id"], X)
                    self.assertEqual(data["evidence"]["anchors"][0]["contribution"], 1 / 2)
                    self.assertNotIn(PRIVATE_MARKER, response.text)
                    self.assertNotIn("\"truth\"", response.text)
            finally:
                if hasattr(service, "close"):
                    service.close()


class AuditErrorLogging(unittest.TestCase):
    def test_invalid_query_and_domain_error_log_only_status_without_raw_input(self):
        from fastapi.testclient import TestClient
        from audit_demo.app import create_app
        from audit_demo.service import AuditService

        class RecordingService(AuditService):
            def __init__(self):
                super().__init__()
                self.events = []

            def record_event(self, action, **metadata):
                self.events.append({"action": action, **metadata})

        service = RecordingService()
        marker = "DO_NOT_PERSIST_RAW_SEARCH_OR_QUERY"
        with TestClient(create_app(service=service)) as client:
            self.assertEqual(client.get("/api/audit", params={"min_degree": marker, "q": marker}).status_code, 422)
            self.assertEqual(client.get("/api/audit", params={"method": marker, "q": marker}).status_code, 422)
        self.assertEqual(len(service.events), 2)
        for event in service.events:
            self.assertEqual(event, {"action": "audit_view", "outcome": "error", "counts": {"status_code": 422}})
        self.assertNotIn(marker, json.dumps(service.events))


if __name__ == "__main__":
    unittest.main()

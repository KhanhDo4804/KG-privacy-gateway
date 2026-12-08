"""Phase 6 tests use approved synthetic documents and an offline model fixture."""
from hashlib import sha256
import json
import os
import unittest
from unittest.mock import Mock, patch
from uuid import uuid4

import psycopg

from audit_storage.postgres import PostgresStore
from audit_storage.settings import Settings
from company_rag.chat import Gateway
from company_rag.chat_storage import KnowledgeStore, contact_id, prepare
from company_rag.knowledge import CHAT_DATASET, build_knowledge, digest, read_source, retrieve
from company_rag.v3_dataset import json_bytes
from llm_client import LLMClient


ALIAS = "PII_" + "A" * 24
OTHER_ALIAS = "PII_" + "B" * 24
CONTACT_MARKER = "nhan-vien@example.test"


def knowledge_fixture(seed=4242):
    entities = [
        {"id": "HN", "type": "branch", "label": "Chi nhánh Hà Nội"},
        {"id": "SMALL", "type": "branch", "label": "Chi nhánh nhóm nhỏ"},
        {"id": "IT", "type": "department", "label": "Kỹ thuật"},
        {"id": "PY", "type": "skill", "label": "Python"},
    ]
    employees = [{"id": f"SRC_{n:05}", "branch": "HN" if n < 11 else "SMALL", "department": "IT",
                  "skills": ["PY", "PY"], "email": CONTACT_MARKER, "full_name": "Tên Kiểm Thử",
                  "medical_condition": "Dấu hiệu hồ sơ riêng"} for n in range(1, 13)]
    return build_knowledge(seed, b"manifest fixture", {"entities": entities, "employees": employees,
                                                     "projects": [{"status": "active"}, {"status": "completed"}]})


class ChatTests(unittest.TestCase):
    def setUp(self):
        self.document = knowledge_fixture()
        self.version = digest(self.document)
        self.store = Mock(spec=KnowledgeStore)
        self.store.load.return_value = self.version, self.document
        self.store.contains_contact.return_value = True

    def test_knowledge_is_deterministic_and_contains_only_safe_aggregates(self):
        self.assertEqual(json_bytes(self.document), json_bytes(knowledge_fixture()))
        self.assertEqual(self.document["source_manifest_sha256"], sha256(b"manifest fixture").hexdigest())
        content = json_bytes(self.document).decode()
        for private in (CONTACT_MARKER, "Tên Kiểm Thử", "SRC_", "Chi nhánh nhóm nhỏ", "Dấu hiệu hồ sơ riêng"):
            self.assertNotIn(private, content)
        self.assertIn("Python (12 người)", content)
        self.assertEqual(retrieve(self.document, "CHI NHANH co bao nhieu nhan vien?")[0]["id"], "MH-02")

    def test_missing_model_shows_retrieval_and_skips_unrelated_queries(self):
        session = Gateway(self.store, 4242, None)
        result = session.ask("Công ty có bao nhiêu dự án?")
        self.assertEqual(result["status"], "pending")
        self.assertEqual(result["message"], "Chưa cấu hình LLM")
        self.assertEqual(result["retrieved"][0]["id"], "MH-04")
        self.assertNotIn("llm", result)
        self.assertEqual(session.ask("Hôm nay có mưa không?")["status"], "insufficient")
        self.assertEqual(session.ask("Email của tôi?")["status"], "denied")
        self.store.session_alias.assert_not_called()

    def test_rag_accepts_only_fetched_citations_and_keeps_question_local(self):
        for code, target in (("MH-04", "cited"), ("MH-06", "pending")):
            with self.subTest(code=code):
                client = LLMClient("mock", mock_text=json.dumps({"status": "cited", "citations": [code]}))
                session = Gateway(self.store, 4242, client)
                with patch.object(client, "chat", wraps=client.chat) as send:
                    result = session.ask(f"Có bao nhiêu dự án? Dữ liệu riêng {CONTACT_MARKER} SRC_00001.")
                self.assertEqual(result["status"], target)
                prompt = send.call_args.args[0]
                self.assertNotIn(CONTACT_MARKER, str(prompt))
                self.assertNotIn("SRC_00001", str(prompt))
                self.assertEqual(json.loads(prompt[1]["content"])["retrieved_documents"][0]["id"], "MH-04")

    def test_dry_run_does_not_mint_alias_or_call_model(self):
        client = LLMClient("mock")
        session = Gateway(self.store, 4242, client, employee="SRC_00001")
        with patch.object(client, "chat") as send:
            for text in ("Email của tôi", "Có bao nhiêu dự án?"):
                result = session.ask(text, dry_run=True)
                self.assertEqual((result["status"], result["planned_calls"], result["requests"]), ("pending", 1, 0))
                self.assertGreater(result["prompt_bytes"], 0)
            send.assert_not_called()
        self.store.session_alias.assert_not_called()

    def test_model_must_echo_exact_alias_and_gateway_checks_returned_field(self):
        self.store.session_alias.return_value = ALIAS
        self.store.resolve_session_alias.return_value = {"entity_type": "employee", "source_field": "email",
            "source_id": contact_id(self.version, "SRC_00001"), "value": CONTACT_MARKER}
        client = LLMClient("mock", mock_text=json.dumps({"reference": ALIAS}))
        session = Gateway(self.store, 4242, client, employee="SRC_00001")
        with patch.object(client, "chat", wraps=client.chat) as send:
            result = session.ask("Email của tôi?")
        prompt = str(send.call_args.args[0])
        self.assertIn(ALIAS, prompt)
        for secret in (CONTACT_MARKER, "SRC_00001", session.source_id, session.session_id):
            self.assertNotIn(secret, prompt)
        self.store.resolve_session_alias.assert_called_once_with(session.session_id, ALIAS)
        self.assertEqual((result["status"], result["value"]), ("resolved", CONTACT_MARKER))
        self.assertNotIn(ALIAS, str(result))
        self.store.resolve_session_alias.reset_mock()
        client = LLMClient("mock", mock_text=json.dumps({"reference": OTHER_ALIAS}))
        session = Gateway(self.store, 4242, client, employee="SRC_00001")
        self.assertEqual(session.ask("Email của tôi")["status"], "pending")
        self.store.resolve_session_alias.assert_not_called()
        self.assertEqual(session.ask("Email của SRC_00002")["status"], "insufficient")
        self.store.resolve_session_alias.return_value["source_field"] = "full_name"
        client = LLMClient("mock", mock_text=json.dumps({"reference": ALIAS}))
        session = Gateway(self.store, 4242, client, employee="SRC_00001")
        result = session.ask("Email của tôi")
        self.assertEqual(result["status"], "denied")
        self.assertNotIn("value", result)

    def test_gateway_checks_expiration_again_after_model_round_trip(self):
        self.store.session_alias.return_value = ALIAS
        client = LLMClient("mock", mock_text=json.dumps({"reference": ALIAS}))
        with patch("company_rag.chat.monotonic", side_effect=[0, 0.1, 0.2, 2.1]):
            result = Gateway(self.store, 4242, client, employee="SRC_00001", ttl_seconds=2).ask("Họ tên của tôi")
        self.assertEqual(result["status"], "expired")
        self.store.resolve_session_alias.assert_not_called()


@unittest.skipUnless(os.environ.get("STORAGE_INTEGRATION") == "1", "Cần PostgreSQL cục bộ")
class ChatStorageTests(unittest.TestCase):
    def test_idempotent_import_permissions_and_real_session_resolution(self):
        settings = Settings.from_env()
        first = prepare(4242, settings)
        self.assertEqual(first, prepare(4242, settings))
        self.assertEqual((first["documents"], first["contacts"]), (6, 600))
        version = first["knowledge_sha256"]
        vault = KnowledgeStore(settings.postgres_vault_dsn, settings.vault_encryption_key)
        with self.assertRaises(psycopg.errors.InsufficientPrivilege), psycopg.connect(settings.postgres_audit_dsn) as connection:
            connection.execute("SELECT document FROM knowledge.snapshots LIMIT 1")
        with self.assertRaises(psycopg.errors.InsufficientPrivilege), psycopg.connect(settings.postgres_audit_dsn) as connection:
            connection.execute("SELECT alias FROM vault.session_aliases LIMIT 1")
        with self.assertRaises(psycopg.errors.InsufficientPrivilege), psycopg.connect(settings.postgres_vault_dsn) as connection:
            connection.execute("UPDATE knowledge.snapshots SET document=document WHERE false")

        client = LLMClient("mock")
        gateway = Gateway(vault, 4242, client, employee="SRC_00001")
        session = gateway.session_id
        source = contact_id(version, "SRC_00001")
        alias = vault.session_alias(session, CHAT_DATASET, version, "employee", source, "email")
        name_alias = vault.session_alias(session, CHAT_DATASET, version, "employee", source, "full_name")
        self.assertNotEqual(alias, name_alias)
        self.assertIsNone(vault.resolve_session_alias(str(uuid4()), alias))
        with patch.object(client, "chat", return_value=LLMClient(
            "mock", mock_text=json.dumps({"reference": alias}),
        ).chat([], purpose="test", max_tokens=8)):
            resolved = gateway.ask("Email của tôi")
        _, private_source = read_source(4242)
        self.assertEqual(resolved["value"], private_source["employees"][0]["email"])

        admin = PostgresStore(settings.postgres_admin_dsn)
        with admin._connect() as connection:
            connection.execute(
                "UPDATE vault.session_aliases SET created_at=clock_timestamp()-interval '2 seconds', "
                "expires_at=clock_timestamp()-interval '1 second' WHERE session_id=%s AND alias=%s", (session, alias),
            )
        self.assertIsNone(vault.resolve_session_alias(session, alias))
        self.assertIsNotNone(vault.resolve_session_alias(session, name_alias))

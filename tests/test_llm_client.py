import os
from contextlib import closing
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import httpx

from llm_client import LLMBudgetExceeded, LLMClient, LLMError, LLMNotConfigured, LLMResult, guard_prompt
from llm_client.agent import run
from llm_client.tasks import schema


class LLMClientTests(unittest.TestCase):
    def test_mock_chat_has_deterministic_result_and_provenance(self):
        client = LLMClient("mock", mock_text="Dữ liệu kiểm thử")
        messages = [{"role": "user", "content": "Mẫu dùng trong test"}]
        options = {
            "purpose": "explain_evidence",
            "temperature": 0,
            "max_tokens": 20,
            "response_format": {"type": "text"},
            "seed": 4242,
        }

        first = client.chat(messages, **options)
        self.assertEqual(first, client.chat(messages, **options))
        self.assertEqual(first, LLMResult("Dữ liệu kiểm thử", "mock", "mock", {}, 0, None))

    def test_provider_defaults_to_unconfigured_openrouter(self):
        with TemporaryDirectory() as temp, patch.dict(os.environ, {}, clear=True), patch(
            "llm_client.dotenv_values", return_value={},
        ):
            client = LLMClient(cache_file=Path(temp) / "test.sqlite3")
            self.assertEqual(client.provider, "openrouter")
            with self.assertRaisesRegex(LLMNotConfigured, "Chưa cấu hình LLM"):
                client.chat([], purpose="explain_evidence", max_tokens=20)
            self.assertEqual(client.requests, 0)

    def test_provider_can_be_selected_in_environment(self):
        with patch.dict(os.environ, {"LLM_PROVIDER": "mock"}):
            client = LLMClient()
        self.assertEqual(client.chat([], purpose="test", max_tokens=20).provider, "mock")

    def test_historical_providers_cannot_issue_requests(self):
        with self.assertRaises(LLMNotConfigured):
            LLMClient("museai")
        # qwen_local (AGENTS.md exception) is never picked up from the environment default ...
        with patch.dict(os.environ, {"LLM_PROVIDER": "qwen_local"}), self.assertRaises(LLMNotConfigured):
            LLMClient()

    def test_local_qwen_is_loopback_only_and_limited_to_the_agent_experiment(self):
        manifest = {"model_name": "qwen3-8b-q4_k_m", "model_sha256": "d" * 64}
        with patch("llm_client.runtime_manifest", return_value=manifest), patch.dict(os.environ, {"LLM_LIVE": "1"}):
            with self.assertRaises(ValueError):
                LLMClient("qwen_local", base_url="https://example.test/v1")
            with TemporaryDirectory() as folder:
                client = LLMClient("qwen_local", cache_file=Path(folder) / "cache.sqlite3")
                self.assertEqual((client.model, client.model_sha256, client.can_call), ("qwen3-8b-q4_k_m", "d" * 64, True))
                with self.assertRaises(LLMNotConfigured):
                    client.chat([{"role": "user", "content": "x"}], purpose="classify_relation", max_tokens=20)
        with patch("llm_client.runtime_manifest", return_value=None), self.assertRaises(LLMNotConfigured):
            LLMClient("qwen_local")

    def test_prompt_gate_blocks_private_identifiers_and_secret_values(self):
        for text in ("SRC_00011", "EXT_00011", "/m/0123", "answer_key", "data/private/input.json",
                     "worker@example.test", "VAULT_ENCRYPTION_KEY", "secret-test-token", "PII_" + "A" * 24):
            with self.subTest(text=text), self.assertRaises(LLMError):
                guard_prompt([{"role": "user", "content": text}], "classify_relation", ("secret-test-token",))
        with self.assertRaises(LLMError):
            guard_prompt([{"role": "user", "content": "IND_00001"}], "fb15k_agent")
        self.assertIn(b"ANO_00001", guard_prompt([{"role": "user", "content": "ANO_00001"}], "v3_agent"))

    def test_openrouter_retries_then_uses_dated_cache_without_prompt_in_audit(self):
        requests = []

        def transport(request):
            requests.append(request)
            if len(requests) == 1:
                return httpx.Response(429)
            return httpx.Response(200, json={"model": "test/model-revision", "id": "test-1",
                "choices": [{"finish_reason": "stop", "message": {"content": '{"text":"offline reply"}'}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 3, "total_tokens": 13}})

        original_client = httpx.Client
        settings = {"LLM_LIVE": "1", "LLM_API_KEY": "test-placeholder", "LLM_MODEL": "test/model"}
        with TemporaryDirectory() as temp, patch.dict(os.environ, settings, clear=True), patch(
            "llm_client.openrouter.Client",
            side_effect=lambda **opts: original_client(**opts, transport=httpx.MockTransport(transport)),
        ), patch("llm_client.dotenv_values", return_value={}), patch("llm_client.sleep"):
            cache = Path(temp) / "test.sqlite3"
            client = LLMClient("openrouter", max_calls=2, cache_file=cache)
            messages = [{"role": "user", "content": "unique test prompt"}]
            response_format = schema({"text": {"type": "string"}})
            first = client.chat(messages, purpose="test", max_tokens=10, response_format=response_format)
            self.assertFalse(first.cached)
            self.assertEqual(first.served_model, "test/model-revision")
            with patch.dict(os.environ, {"LLM_LIVE": "0", "LLM_API_KEY": ""}):
                offline = LLMClient("openrouter", cache_file=cache)
                cached = offline.chat(messages, purpose="test", max_tokens=10, response_format=response_format)
                self.assertTrue(cached.cached)
                self.assertEqual(cached.created_at, first.created_at)
                self.assertEqual(offline.requests, 0)
            self.assertEqual(client.requests, 2)
            with self.assertRaises(LLMBudgetExceeded):
                client.chat(messages, purpose="test", max_tokens=11)
            with closing(sqlite3.connect(cache)) as db:
                values = [row[0] for row in db.execute("SELECT event FROM audit ORDER BY id")]
            self.assertEqual([json.loads(v)["status"] for v in values], ["retry_429", "completed", "cached", "budget"])
            self.assertNotIn("unique test prompt", "".join(values))
            self.assertNotIn("offline reply", "".join(values))
            self.assertNotIn(settings["LLM_API_KEY"], "".join(values))
            self.assertEqual([request.url.host for request in requests], ["openrouter.ai", "openrouter.ai"])
            request = requests[-1]
            self.assertEqual(request.url.path, "/api/v1/chat/completions")
            self.assertEqual(request.headers["Authorization"], "Bearer test-placeholder")
            body = json.loads(request.content)
            self.assertTrue(body["response_format"]["json_schema"]["strict"])
            self.assertEqual(body["response_format"]["json_schema"]["schema"], response_format["schema"])
            self.assertEqual(body["provider"]["data_collection"], "deny")

    def test_yonsepo_sends_strict_schema_to_its_own_address_and_only_drafts_policies(self):
        requests = []

        def transport(request):
            requests.append(request)
            return httpx.Response(200, json={"model": "served-model", "id": "test-1",
                "choices": [{"finish_reason": "stop", "message": {"content": '{"text":"nháp"}'}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 3, "total_tokens": 13}})

        original_client = httpx.Client
        settings = {"LLM_PROVIDER": "yonsepo", "LLM_LIVE": "1", "LLM_API_KEY": "test-placeholder", "LLM_MODEL": "test-model"}
        with TemporaryDirectory() as temp, patch.dict(os.environ, settings, clear=True), patch(
            "llm_client.openrouter.Client",
            side_effect=lambda **opts: original_client(**opts, transport=httpx.MockTransport(transport)),
        ), patch("llm_client.dotenv_values", return_value={}):
            client = LLMClient(cache_file=Path(temp) / "test.sqlite3")
            self.assertEqual((client.provider, client.can_call), ("yonsepo", True))
            messages = [{"role": "user", "content": "x"}]
            result = client.chat(messages, purpose="policy_draft", max_tokens=10, seed=4242,
                                 response_format=schema({"text": {"type": "string"}}))
            self.assertEqual((result.provider, result.served_model), ("yonsepo", "served-model"))
            for purpose in ("two_key_agent", "v3_agent", "fb15k_agent", "classify_relation"):
                with self.subTest(purpose=purpose), self.assertRaisesRegex(LLMNotConfigured, "Chưa cấu hình LLM"):
                    client.chat(messages, purpose=purpose, max_tokens=10)
            # The agent commands write a report after run(), so a refused provider must raise, dry run included.
            for dry_run in (True, False):
                with self.subTest(dry_run=dry_run), self.assertRaisesRegex(LLMNotConfigured, "Chưa cấu hình LLM"):
                    run(None, [], client, purpose="two_key_agent", dry_run=dry_run)
            for address in ("https://openrouter.ai/api/v1", "http://yonsepo.tech/v1", "https://yonsepo.tech.example.test/v1"):
                with self.subTest(address=address), self.assertRaises(ValueError):
                    LLMClient("yonsepo", base_url=address)
            with patch.dict(os.environ, {"LLM_API_KEY": ""}):
                self.assertFalse(LLMClient().can_call)
        self.assertEqual([str(request.url) for request in requests], ["https://yonsepo.tech/v1/chat/completions"])
        body = json.loads(requests[0].content)
        self.assertNotIn("provider", body)
        self.assertEqual((body["temperature"], body["seed"], body["max_tokens"]), (0, 4242, 10))
        self.assertTrue(body["response_format"]["json_schema"]["strict"])

    def test_non_openrouter_address_is_refused(self):
        with self.assertRaises(ValueError):
            LLMClient("openrouter", base_url="https://example.test/v1")

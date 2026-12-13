"""Shared model interface with private caching, budgets and audit metadata."""
from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from contextlib import closing, contextmanager
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import re
import sqlite3
from threading import Lock
from time import perf_counter, sleep

from dotenv import dotenv_values

from .local import DEFAULT_URL as LOCAL_URL, PURPOSES as LOCAL_PURPOSES, LocalAdapter, runtime_manifest
from .openrouter import YONSEPO_PURPOSES, OpenRouterAdapter, ProviderError, YonsepoAdapter


ROOT = Path(__file__).resolve().parents[1]
_ENV_FILE = ROOT / ".env"
CACHE_FILE = ROOT / "data/private/llm_cache/requests.sqlite3"
MAX_TOKENS = 8192  # one policy draft for about 30 relations needs 3,000 to 4,000
_REMOTE = {"openrouter": OpenRouterAdapter, "yonsepo": YonsepoAdapter}
# Exceptions in AGENTS.md; providers not listed here take any purpose.
_PURPOSES = {"qwen_local": LOCAL_PURPOSES, "yonsepo": YONSEPO_PURPOSES}
LLM_NOT_CONFIGURED = "Chưa cấu hình LLM"
_PRIVATE = re.compile(
    r"(?<!\w)(?:(?:SRC|EXT|OUT|OUTSIDER)_\d+|DIR_[a-f0-9]+|(?:[\w.+'-]+)@[\w.-]+\.[a-z]{2,})\b|"
    r"/m/[a-z\d_]+\b|data[/\\]private\b|(?:postgres(?:ql)?|neo4j)://|"
    r"(?<!\w)(?:answer[_ -]?keys?|ground[_ -]?truth|identity[_ -]?map|employee_id|"
    r"public_identity|move_events|vault|evaluation|\.env(?:\.storage)?|[A-Z0-9_]*(?:API_KEY|PASSWORD|ENCRYPTION_KEY|_DSN|_TOKEN))\b|"
    r"\bsk-[a-z0-9_-]{12,}|-----BEGIN [A-Z ]*PRIVATE KEY-----", re.I,
)


class LLMError(RuntimeError):
    """A sanitized model or response failure."""


class LLMNotConfigured(LLMError):
    """The provider is not enabled for real inference."""


class LLMBudgetExceeded(LLMError):
    """A run may not issue any more provider requests."""


def json_bytes(value) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


@dataclass(frozen=True)
class LLMResult:
    text: str
    provider: str
    model: str
    usage: Mapping[str, int]
    latency_ms: float
    request_id: str | None
    cached: bool = False
    created_at: str | None = None
    served_model: str | None = None


def guard_prompt(messages: Sequence[Mapping[str, object]], purpose: str, forbidden=()) -> bytes:
    for row in messages:
        if (row.keys() != {"role", "content"} or row["role"] not in {"system", "user", "assistant"}
                or not isinstance(row["content"], str)):
            raise LLMError("Prompt phải gồm các tin nhắn văn bản hợp lệ.")
        text = row["content"]
        if (_PRIVATE.search(text) or any(value in text for value in forbidden)
                or purpose != "gateway_contact" and re.search(r"\bPII_[a-zA-Z0-9_-]{24}", text)
                or purpose == "fb15k_agent" and re.search(r"\bIND_\d{5}\b", text)):
            raise LLMError("Prompt bị chặn do chứa dấu hiệu dữ liệu riêng.")
    return json_bytes(list(messages))


class LLMClient:
    def __init__(self, provider: str | None = None, *, mock_text: str = "Phản hồi kiểm thử.",
                 base_url: str | None = None, timeout: float | None = None, max_calls: int | None = None,
                 cache_file: Path | None = None):
        values = {**dotenv_values(_ENV_FILE, interpolate=False), **os.environ}
        self.provider = (provider or values.get("LLM_PROVIDER") or "openrouter").strip().lower()
        # qwen_local is the one exception in AGENTS.md: chosen explicitly by the closed-book experiment, never as the
        # environment default, loopback only, and only for the purposes in llm_client.local.PURPOSES.
        local = self.provider == "qwen_local" and provider is not None
        if self.provider not in {*_REMOTE, "mock"} and not local:
            raise LLMNotConfigured(LLM_NOT_CONFIGURED)
        manifest = runtime_manifest() if local else None
        if local and manifest is None:
            raise LLMNotConfigured(LLM_NOT_CONFIGURED)
        self.model = ("mock" if self.provider == "mock" else manifest["model_name"] if local
                      else (values.get("LLM_MODEL") or "pending").strip() or "pending")
        self.model_sha256 = manifest.get("model_sha256") if local else None
        self.live = values.get("LLM_LIVE") == "1"
        api_key = (values.get("LLM_API_KEY") or "").strip()
        default_timeout = 300 if local else 60
        timeout = float(values.get("LLM_TIMEOUT_S") or default_timeout) if timeout is None else timeout
        self._limit = int(values.get("LLM_MAX_CALLS_PER_RUN") or 20) if max_calls is None else max_calls
        if not math.isfinite(timeout) or timeout <= 0 or self._limit <= 0:
            raise ValueError("Giới hạn lời gọi và timeout LLM phải dương.")
        if local:
            self._adapter = LocalAdapter(base_url or values.get("LLM_LOCAL_BASE_URL") or LOCAL_URL, timeout)
        else:
            adapter = _REMOTE.get(self.provider)
            self._adapter = adapter and adapter(base_url or values.get("LLM_BASE_URL") or adapter.URL, api_key, timeout)
        self.can_call = (self.live and self.model != "pending"
                         and (local or self.provider in _REMOTE and bool(api_key)))
        self._requests = 0
        self._budget_lock = Lock()
        self._mock_text = mock_text
        self._file = cache_file if cache_file is not None else CACHE_FILE
        secrets = {**dotenv_values(ROOT / ".env.storage", interpolate=False), **values}
        self._forbidden = tuple(value for name, value in secrets.items()
                                if isinstance(value, str) and len(value) >= 8
                                and name.endswith(("API_KEY", "PASSWORD", "ENCRYPTION_KEY", "_DSN", "_TOKEN")))

    @property
    def requests(self):
        with self._budget_lock:
            return self._requests

    def require_purpose(self, purpose: str):
        """Stop before any prompt, request or output file when the provider is limited to other purposes."""
        allowed = _PURPOSES.get(self.provider)
        if allowed is not None and purpose not in allowed:
            raise LLMNotConfigured(f"{LLM_NOT_CONFIGURED}: provider {self.provider} chỉ dùng cho {', '.join(sorted(allowed))}.")

    @contextmanager
    def _db(self):
        self._file.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self._file, timeout=15)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS responses (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS audit (id INTEGER PRIMARY KEY, event TEXT NOT NULL)")
            yield db

    def _audit(self, purpose, digest, status, elapsed=0, usage=None, key=None, result=None):
        event = {"event": "llm_call", "occurred_at": datetime.now(timezone.utc).isoformat(),
                 "purpose": purpose, "provider": self.provider, "model": self.model,
                 "prompt_sha256": digest, "status": status, "latency_ms": round(elapsed, 2), "usage": usage or {}}
        with self._db() as db:
            db.execute("INSERT INTO audit(event) VALUES (?)", (json_bytes(event).decode(),))
            if result is not None:
                db.execute("INSERT OR IGNORE INTO responses VALUES (?,?)", (key, json_bytes(asdict(result)).decode()))

    def chat(self, messages: Sequence[Mapping[str, object]], *, purpose: str, temperature: float = 0,
             max_tokens: int, response_format: Mapping[str, object] | None = None,
             seed: int | None = None, validate: Callable[[LLMResult], object] | None = None) -> LLMResult:
        if not re.fullmatch(r"[a-z][a-z0-9_]{0,39}", purpose) or type(max_tokens) is not int or not 1 <= max_tokens <= MAX_TOKENS:
            raise ValueError("Mục đích hoặc ngân sách token không hợp lệ.")
        self.require_purpose(purpose)
        try:
            digest = sha256(guard_prompt(messages, purpose, self._forbidden)).hexdigest()
        except LLMError:
            if self.provider != "mock":
                try:
                    blocked_digest = sha256(json_bytes(list(messages))).hexdigest()
                except (ValueError, TypeError):
                    blocked_digest = None
                self._audit(purpose, blocked_digest, "blocked")
            raise
        if self.provider == "mock":
            result = LLMResult(self._mock_text, "mock", "mock", {}, 0, None)
            if validate is not None:
                validate(result)
            return result
        if self.model == "pending":
            self._audit(purpose, digest, "pending")
            raise LLMNotConfigured(LLM_NOT_CONFIGURED)

        options = {"temperature": temperature, "max_tokens": max_tokens,
                   "response_format": response_format, "seed": seed}
        params = self._adapter.options(purpose, {name: value for name, value in options.items() if value is not None})
        key = sha256(json_bytes([purpose, self.provider, self.model, self._adapter.base_url, digest, params])).hexdigest()
        cache = purpose not in {"gateway_contact", "policy_draft"}
        if cache:
            with self._db() as db:
                cached = db.execute("SELECT value FROM responses WHERE key=?", (key,)).fetchone()
            if cached:
                result = replace(LLMResult(**json.loads(cached[0])), cached=True, latency_ms=0)
                try:
                    if validate is not None:
                        validate(result)
                except LLMError:
                    with self._db() as db:
                        db.execute("DELETE FROM responses WHERE key=? AND value=?", (key, cached[0]))
                    self._audit(purpose, digest, "invalid_cached_response")
                else:
                    self._audit(purpose, digest, "cached", usage=result.usage)
                    return result
        if not self.can_call:
            self._audit(purpose, digest, "pending")
            raise LLMNotConfigured(LLM_NOT_CONFIGURED)

        with self._adapter.connection() as connection:
            for attempt in range(4):
                with self._budget_lock:
                    if self._requests >= self._limit:
                        self._audit(purpose, digest, "budget")
                        raise LLMBudgetExceeded("Đã dùng hết ngân sách gọi LLM của lượt chạy.")
                    self._requests += 1
                started = perf_counter()
                try:
                    output, served_model, usage, request_id = self._adapter.complete(connection, self.model, list(messages), params)
                except ProviderError as error:
                    retry = attempt < 3 and error.retryable
                    status = f"retry_{error.status.removeprefix('http_')}" if retry else error.status
                    self._audit(purpose, digest, status, (perf_counter() - started) * 1000)
                    if retry:
                        sleep(0.5 * 2 ** attempt)
                        continue
                    raise LLMError(f"Lời gọi {self.provider} không hoàn thành ({error.status}).") from None
                elapsed = (perf_counter() - started) * 1000
                try:
                    guard_prompt([{"role": "assistant", "content": output}], purpose, self._forbidden)
                except LLMError:
                    self._audit(purpose, digest, "blocked_response", elapsed, usage)
                    raise LLMError("Phản hồi LLM chứa dấu hiệu dữ liệu riêng.") from None
                result = LLMResult(output, self.provider, self.model, usage, round(elapsed, 2), request_id,
                                   created_at=datetime.now(timezone.utc).isoformat(), served_model=served_model)
                if validate is not None:
                    try:
                        validate(result)
                    except LLMError:
                        self._audit(purpose, digest, "invalid_response", elapsed, usage)
                        raise
                self._audit(purpose, digest, "completed", elapsed, usage, key, result if cache else None)
                return result

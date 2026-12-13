"""Loopback transport for the local Qwen runtime (llama.cpp `llama-server`, OpenAI-compatible).

Only for the closed-book identity experiment that AGENTS.md allows as an exception: the request never leaves
this machine, so the base URL must be a loopback address."""
from pathlib import Path
import json
from urllib.parse import urlsplit

from .openrouter import OpenRouterAdapter


DEFAULT_URL = "http://127.0.0.1:8081/v1"
RUNTIME = Path(__file__).resolve().parents[1] / "tmp" / "llama-runtime" / "qwen3" / "runtime.json"
LOOPBACK = {"127.0.0.1", "localhost", "::1"}
PURPOSES = {"two_key_agent"}


def runtime_manifest() -> dict | None:
    """Model name and SHA-256 written by `python -m local_llm setup`, or None if the runtime is absent."""
    if not RUNTIME.is_file():
        return None
    manifest = json.loads(RUNTIME.read_text(encoding="utf-8"))
    return manifest if isinstance(manifest, dict) and manifest.get("model_name") else None


class LocalAdapter(OpenRouterAdapter):
    EXTRA_BODY = None

    def __init__(self, base_url, timeout):
        self.base_url = base_url.rstrip("/")
        parts = urlsplit(self.base_url)
        if parts.scheme != "http" or parts.hostname not in LOOPBACK:
            raise ValueError("LLM_LOCAL_BASE_URL phải là địa chỉ loopback (127.0.0.1).")
        self.api_key = "local"
        self.timeout = timeout

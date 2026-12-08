"""Legacy Qwen runtime kept for the historical Phase 5 setup."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys

import httpx


ROOT = Path(__file__).resolve().parents[1]
RUNTIME_PATH = ROOT / "tmp" / "llama-runtime" / "qwen3" / "runtime.json"
DEFAULT_PORT = 8081


def _port(value: str) -> int:
    parsed = int(value)
    if not 1 <= parsed <= 65535:
        raise argparse.ArgumentTypeError("Port must be between 1 and 65535")
    return parsed


def _runtime() -> dict:
    if not RUNTIME_PATH.is_file():
        raise ValueError("Local model is not prepared. Run: python -m local_llm setup")
    manifest = json.loads(RUNTIME_PATH.read_text(encoding="utf-8"))
    required = ("model_path", "server_path", "model_name", "release", "model_sha256")
    if not isinstance(manifest, dict) or any(not isinstance(manifest.get(key), str) or not manifest[key]
                                             for key in required):
        raise ValueError("The local model runtime manifest is incomplete. Run setup again.")
    return manifest


def _endpoint(port: int) -> str:
    return f"http://127.0.0.1:{port}"


def _server_status(client: httpx.Client, model_name: str) -> dict:
    health_response = client.get("/health")
    if health_response.status_code == 503:
        return {"status": "loading", "health_http_status": 503}
    health_response.raise_for_status()
    health = health_response.json()
    models_response = client.get("/v1/models")
    models_response.raise_for_status()
    model_ids = [row.get("id") for row in models_response.json().get("data", [])
                 if isinstance(row, dict) and isinstance(row.get("id"), str)]
    return {"status": "ok" if health.get("status") == "ok" and model_name in model_ids else "model_mismatch",
            "health_http_status": health_response.status_code, "health": health, "models": model_ids}


def status(port: int) -> int:
    manifest = _runtime()
    try:
        with httpx.Client(base_url=_endpoint(port), timeout=10, trust_env=False) as client:
            result = _server_status(client, manifest["model_name"])
    except (httpx.HTTPError, ValueError):
        result = {"status": "unavailable"}
    print(json.dumps({**result, "base_url": _endpoint(port), "model_name": manifest["model_name"]},
                     ensure_ascii=False, indent=2))
    return 0 if result["status"] == "ok" else 1


def serve(port: int, *, cpu: bool = False, device: str = "Vulkan1", context: int = 12288) -> int:
    manifest = _runtime()
    server = Path(manifest["server_path"]).resolve()
    model = Path(manifest["model_path"]).resolve()
    for path in (server, model):
        if not path.is_relative_to(ROOT) or not path.is_file():
            raise ValueError("The server/model file is missing from this workspace. Run setup again.")
    command = [str(server), "--model", str(model), "--alias", manifest["model_name"],
               "--host", "127.0.0.1", "--port", str(port), "--ctx-size", str(context),
               "--n-gpu-layers", "0" if cpu else "99", "--device", "none" if cpu else device, "--parallel", "1",
               "--batch-size", "256", "--ubatch-size", "128", "--threads", "8",
               "--flash-attn", "on", "--jinja", "--reasoning", "off", "--reasoning-budget", "0",
               "--no-webui", "--log-disable",
               "--cors-origins", "localhost", "--no-cors-credentials"]
    print(f"Starting {manifest['model_name']} at {_endpoint(port)} ({'CPU' if cpu else manifest.get('backend', 'GPU')}).", flush=True)
    return subprocess.run(command, cwd=server.parent, check=False).returncode


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Runtime Qwen3-8B Q4_K_M lưu từ Phase 5")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("setup", help="Download and verify the pinned model and runtime")
    run = commands.add_parser("serve", help="Serve the model in this terminal until stopped")
    run.add_argument("--port", type=_port, default=DEFAULT_PORT)
    run.add_argument("--cpu", action="store_true", help="Use CPU-only inference")
    run.add_argument("--context", type=int, choices=(4096, 8192, 12288, 16384), default=12288)
    run.add_argument("--device", default="Vulkan1", help="GPU device from llama-server --list-devices (default: NVIDIA Vulkan1 on this laptop)")
    inspect = commands.add_parser("status", help="Check local health and loaded model")
    inspect.add_argument("--port", type=_port, default=DEFAULT_PORT)
    commands.add_parser("test", help="Xem thông báo về chế độ LLM hiện tại")
    args = parser.parse_args(argv)
    try:
        if args.command == "setup":
            from .setup import setup_model
            manifest = setup_model()
            if manifest is not None:
                print(json.dumps(manifest, ensure_ascii=False, indent=2))
            return 0
        if args.command == "serve":
            return serve(args.port, cpu=args.cpu, device=args.device, context=args.context)
        if args.command == "status":
            return status(args.port)
        print("Dự án dùng OpenRouter. Xem docs/llm_v3.md.")
        return 0
    except KeyboardInterrupt:
        return 130
    except (OSError, ValueError) as error:
        print(json.dumps({"status": "error", "detail": str(error)}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

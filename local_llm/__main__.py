"""Host and test the standalone local Qwen model without changing demo results."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import subprocess
import sys
import time
import unicodedata

import httpx


ROOT = Path(__file__).resolve().parents[1]
RUNTIME_PATH = ROOT / "tmp" / "llama-runtime" / "qwen3" / "runtime.json"
REPORT_PATH = ROOT / "reports" / "qwen3_local_validation.json"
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


def _metadata(manifest: dict) -> dict:
    keys = ("model_name", "model_repo", "model_revision", "model_sha256", "model_path",
            "server_path", "release", "backend", "device")
    return {key: manifest[key] for key in keys if key in manifest}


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


def serve(port: int, *, cpu: bool = False, device: str = "Vulkan1") -> int:
    manifest = _runtime()
    server = Path(manifest["server_path"]).resolve()
    model = Path(manifest["model_path"]).resolve()
    for path in (server, model):
        if not path.is_relative_to(ROOT) or not path.is_file():
            raise ValueError("The server/model file is missing from this workspace. Run setup again.")
    command = [str(server), "--model", str(model), "--alias", manifest["model_name"],
               "--host", "127.0.0.1", "--port", str(port), "--ctx-size", "4096",
               "--n-gpu-layers", "0" if cpu else "99", "--device", "none" if cpu else device, "--parallel", "1",
               "--batch-size", "256", "--ubatch-size", "128", "--threads", "8",
               "--flash-attn", "on", "--jinja", "--reasoning", "off",
               "--cors-origins", "localhost", "--no-cors-credentials"]
    print(f"Starting {manifest['model_name']} at {_endpoint(port)} ({'CPU' if cpu else manifest.get('backend', 'GPU')}).", flush=True)
    return subprocess.run(command, cwd=server.parent, check=False).returncode


def _save_report(report: dict) -> None:
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
                           encoding="utf-8")


def test_model(port: int, *, timeout: float = 180) -> int:
    manifest = _runtime()
    settings = {"temperature": .7, "top_p": .8, "top_k": 20, "min_p": 0,
                "presence_penalty": 1.5, "seed": 4242, "max_tokens": 128,
                "stream": False}
    prompts = [
        {"name": "vietnamese_answer", "prompt": "Trả lời bằng tiếng Việt, chỉ một câu: Hà Nội là thủ đô của nước nào? /no_think",
         "expected": "Việt Nam"},
        {"name": "arithmetic", "prompt": "Chỉ trả lời một số: 17 nhân 23 bằng bao nhiêu? /no_think",
         "expected": "391"},
    ]
    report = {"schema_version": "1.0", "status": "failed",
              "tested_at_utc": datetime.now(timezone.utc).isoformat(),
              "endpoint": _endpoint(port) + "/v1/chat/completions",
              "source": _metadata(manifest), "source_metadata_from": "runtime_manifest",
              "settings": settings, "tests": []}
    try:
        with httpx.Client(base_url=_endpoint(port), timeout=timeout, trust_env=False) as client:
            report["server"] = _server_status(client, manifest["model_name"])
            if report["server"]["status"] != "ok":
                report["error"] = "The expected local model is not ready."
            else:
                for item in prompts:
                    payload = {"model": manifest["model_name"], **settings, "messages": [
                        {"role": "system", "content": "Bạn là trợ lý. Trả lời trực tiếp, ngắn gọn bằng tiếng Việt."},
                        {"role": "user", "content": item["prompt"]},
                    ]}
                    started = time.perf_counter()
                    response = client.post("/v1/chat/completions", json=payload)
                    latency = time.perf_counter() - started
                    response.raise_for_status()
                    answer = response.json()
                    choices = answer.get("choices", [])
                    choice = choices[0] if choices else {}
                    output = choice.get("message", {}).get("content")
                    output = output if isinstance(output, str) else ""
                    normalized = unicodedata.normalize("NFKC", output).casefold()
                    expected_found = (unicodedata.normalize("NFKC", item["expected"]).casefold() in normalized
                                      if item["name"] == "vietnamese_answer"
                                      else bool(re.search(r"(?<!\d)391(?!\d)", normalized)))
                    checks = {"nonempty_output": bool(output.strip()), "expected_answer_found": expected_found,
                              "completed": choice.get("finish_reason") == "stop"}
                    result = {**item, "status": "passed" if all(checks.values()) else "failed",
                              "http_status": response.status_code, "latency_seconds": round(latency, 6),
                              "output": output, "finish_reason": choice.get("finish_reason"),
                              "server_model": answer.get("model"), "usage": answer.get("usage"),
                              "timings": answer.get("timings"), "checks": checks}
                    report["tests"].append(result)
                    print(json.dumps({"test": item["name"], "status": result["status"],
                                      "latency_seconds": result["latency_seconds"], "output": output}, ensure_ascii=False),
                          flush=True)
                if len(report["tests"]) == len(prompts) and all(item["status"] == "passed" for item in report["tests"]):
                    report["status"] = "passed"
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as error:
        report["error"] = f"Local inference did not complete ({type(error).__name__})."
    _save_report(report)
    print(json.dumps({"status": report["status"], "report": str(REPORT_PATH),
                      "completed_tests": len(report["tests"])}, ensure_ascii=False, indent=2))
    return 0 if report["status"] == "passed" else 1


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Prepare, host and test standalone Qwen3-8B Q4_K_M locally")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("setup", help="Download and verify the pinned model and runtime")
    run = commands.add_parser("serve", help="Serve the model in this terminal until stopped")
    run.add_argument("--port", type=_port, default=DEFAULT_PORT)
    run.add_argument("--cpu", action="store_true", help="Use CPU-only inference")
    run.add_argument("--device", default="Vulkan1", help="GPU device from llama-server --list-devices (default: NVIDIA Vulkan1 on this laptop)")
    inspect = commands.add_parser("status", help="Check local health and loaded model")
    inspect.add_argument("--port", type=_port, default=DEFAULT_PORT)
    trial = commands.add_parser("test", help="Run two real prompts and save measured results")
    trial.add_argument("--port", type=_port, default=DEFAULT_PORT)
    trial.add_argument("--timeout", type=float, default=180, help="Inference timeout in seconds")
    args = parser.parse_args(argv)
    try:
        if args.command == "setup":
            from .setup import setup_model
            manifest = setup_model()
            if manifest is not None:
                print(json.dumps(manifest, ensure_ascii=False, indent=2))
            return 0
        if args.command == "serve":
            return serve(args.port, cpu=args.cpu, device=args.device)
        if args.command == "status":
            return status(args.port)
        if args.timeout <= 0:
            parser.error("--timeout must be positive")
        return test_model(args.port, timeout=args.timeout)
    except KeyboardInterrupt:
        return 130
    except (OSError, ValueError) as error:
        print(json.dumps({"status": "error", "detail": str(error)}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

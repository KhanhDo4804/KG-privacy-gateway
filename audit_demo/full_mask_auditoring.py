"""Auditoring routes for the fully masked release. Scoring runs in the evaluator subprocess; the web reads counts."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from .service import DataError
from .v3 import role


INTERNAL = ("steward", "auditor", "evaluator")
WORKER = "risk_engine.full_mask_auditoring"
NO_STORE = {"Cache-Control": "no-store"}


def run_worker(root: Path, *arguments: str) -> None:
    try:
        subprocess.run([sys.executable, "-m", WORKER, *arguments], cwd=root, check=True, timeout=180,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError) as error:
        message = {"fix": "Không hoàn tất được Fix.", "reset": "Không bỏ được bản đã Fix."}.get(
            arguments[0], "Không kiểm toán được bản che hết.")
        raise DataError(message, 503) from error


def current_fix(root: Path) -> dict:
    from risk_engine.full_mask_auditoring import read_working

    try:
        working = read_working(root)
    except (DataError, KeyError, TypeError, ValueError) as error:
        raise DataError("Bản đã Fix không khớp bản che hết hiện tại. Hãy bấm Fix lại.", 409) from error
    if working is None:
        return {"fixed": False, "changes": None}
    return {"fixed": True, "changes": {fix: row["changes"] for fix, row in working["fixes"].items()}}


def create_full_mask_router(service, ensure_offline_auditoring) -> APIRouter:
    router = APIRouter(prefix="/api/full-mask")
    root = Path(service.root)

    def access(request: Request) -> None:
        ensure_offline_auditoring(request)
        role(request, *INTERNAL)

    @router.get("/auditoring/state")
    def state(request: Request):
        access(request)
        return JSONResponse(current_fix(root), headers=NO_STORE)

    @router.post("/auditoring")
    def audit(request: Request):
        access(request)
        from risk_engine.full_mask_auditoring import read_audit

        run_worker(root, "audit")
        try:
            result = read_audit(root)
        except DataError:
            raise
        except (KeyError, TypeError, ValueError) as error:
            raise DataError("Kết quả kiểm toán bản che hết chưa hợp lệ.", 503) from error
        return JSONResponse(result, headers=NO_STORE)

    @router.post("/auditoring/fix")
    def fix(request: Request):
        """Generalize the original release for the next audit."""
        access(request)
        run_worker(root, "fix")
        result = current_fix(root)
        if not result["fixed"]:
            raise DataError("Evaluator chưa lưu bản đã Fix.", 503)
        return JSONResponse(result, headers=NO_STORE)

    @router.post("/auditoring/reset")
    def reset(request: Request):
        access(request)
        run_worker(root, "reset")
        return JSONResponse(current_fix(root), headers=NO_STORE)

    return router


def offline_full_mask_html(index: Path, root: Path) -> str:
    """Embed the confirmed rows of the current audit in the loopback page only."""
    from risk_engine.full_mask_auditoring import read_audit

    try:
        data = {"rows": read_audit(Path(root), include_rows=True)["rows"]}
    except (DataError, KeyError, TypeError, ValueError, OSError):
        data = {"rows": {}}
    json_data = json.dumps(data, separators=(",", ":"), ensure_ascii=False).replace("<", "\\u003c")
    element = f'<script type="application/json" id="offline-full-mask-reports">{json_data}</script>'
    return Path(index).read_text(encoding="utf-8").replace("</head>", f"{element}\n</head>", 1)

"""Serve the hash-pinned UI1 public release."""
import hashlib
import json
from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from .service import DataError


MANIFEST_SHA256 = "7265e117c0475e88b9accddb6e75c50293907d6430b569777963fc430274bd99"


def verified_json(path: Path, expected: str) -> dict:
    try:
        raw = path.read_bytes()
    except OSError:
        raise DataError("Không đọc được tệp dữ liệu của luồng bài báo.", 503) from None
    if hashlib.sha256(raw).hexdigest() != expected:
        raise DataError("Dữ liệu luồng bài báo không khớp mã kiểm tra SHA-256.", 503)
    return json.loads(raw)


def create_paper_flow_router(root: Path) -> APIRouter:
    router = APIRouter(prefix="/api/paper-flow")
    folder = root / "data/demo/paper_flow"

    def manifest():
        return verified_json(folder / "manifest.json", MANIFEST_SHA256)

    def with_positions(entry):
        data = verified_json(folder / entry["file"], entry["sha256"])
        graph = data.get("subgraph", data)
        layout = graph["layout"]
        layout["positions"] = verified_json(folder / layout["file"], layout["sha256"])
        return JSONResponse(data)

    @router.get("/cases")
    def cases():
        release = manifest()
        return {key: release[key] for key in ("cases", "seed", "selection", "sampling_note")}

    @router.get("/overview")
    def overview():
        return with_positions(manifest()["overview"])

    @router.get("/trace")
    def trace(corpus: str, target: str):
        for entry in manifest()["cases"]:
            if entry["corpus"] == corpus and entry["target"] == target:
                return with_positions(entry)
        raise DataError("Không tìm thấy ca của corpus và mã đích này trong bản phát hành.", 404)

    return router

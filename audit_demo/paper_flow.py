"""Serve the hash-pinned UI1 public release."""
import hashlib
import json
from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from .service import DataError


MANIFEST_SHA256 = "7265e117c0475e88b9accddb6e75c50293907d6430b569777963fc430274bd99"
# Số đo offline toàn corpus (strict top-1, hòa tính là trượt) mà bước 6 hiển thị.
# Đọc thẳng tệp tóm tắt nhỏ này thay vì gọi /api/audit chín lần: mỗi lần gọi
# phải nạp cả đồ thị corpus và tính lại mọi dòng, làm treo máy chủ trình chiếu.
SUMMARY_SHA256 = {
    "05": "4c8903608e91c6995067d4f184072fa79b648560cf1702ddb02a1262d8428ecd",
    "15": "7481e67c6cfbecc4d7ce46c5b9383f71d2a377721d25d97d0b3f5ffedc9c6420",
}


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

    @router.get("/metrics")
    def metrics(corpus: str):
        expected = SUMMARY_SHA256.get(corpus)
        if expected is None or all(entry["corpus"] != corpus for entry in manifest()["cases"]):
            raise DataError("Corpus này không có trong bản phát hành luồng bài báo.", 404)
        summary = verified_json(root / "data/demo/corpora" / corpus / "summary.json", expected)
        subjects = summary["subjects"]
        return {"corpus": corpus, "subjects": subjects, "scoring": summary.get("scoring"),
                "methods": {method: {"rho": row.get("rho"), "hits": row.get("hits"), "subjects": subjects}
                            for method, row in summary["methods"].items()}}

    return router

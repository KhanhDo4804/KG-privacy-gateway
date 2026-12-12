"""Gateway employee portal API: minimal sign-in, audit of four uploaded files, Fix and export.

- Accounts come from `gateway_config.json`; each password and the session key are read from `.env` (never committed).
  The session is an HttpOnly cookie signed with HMAC-SHA256 and carries the e-mail, role and expiry.
- Uploaded files, results, the account and the time are kept in `data/private/gateway_runs/<run_id>/`.
- The approved relation policy per kind is `data/private/gateway_policy/<kind>/quan_he.csv`; the fully masked
  threshold is `data/private/gateway_policy/policy.json` (default 0.09). The client never sends either.
- Responses carry aggregates and `ANO_` keys only: never mapping rows, employee codes, public profiles, original
  facts, violation paths or the answer key.
"""
from __future__ import annotations

import base64
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets
from urllib.parse import urlsplit

from dotenv import dotenv_values
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile

from risk_engine.export_gateway import FILES, KINDS
from risk_engine.full_mask_ladder import PERCENT_THRESHOLD
from risk_engine.gateway_audit import PolicyMismatch, Settings, audit, fix, fixed_draft, read_upload

CONFIG = Path(__file__).with_name("gateway_config.json")
COOKIE = "gw_session"
FIELDS = {"ban_nhap": "ban_nhap.tsv", "kg_goc": "kg_goc.tsv", "anh_xa": "anh_xa.tsv", "quan_he": "quan_he.csv"}
RUN_ID = re.compile(r"[0-9a-f]{32}")
NO_STORE = {"Cache-Control": "no-store"}
EXPORT_NAME = "ban_nhap_da_sua.tsv"


class GatewayError(Exception):
    def __init__(self, message: str, status_code: int = 400, **extra):
        super().__init__(message)
        self.status_code, self.extra = status_code, extra


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(min_length=3, max_length=120)
    password: str = Field(min_length=1, max_length=200)


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Gateway:
    """State of the API: configuration, secrets and the trusted-zone folders."""

    def __init__(self, root: Path, config: dict | None = None, env: dict | None = None):
        self.config = config if config is not None else json.loads(CONFIG.read_bytes())
        self.env = env if env is not None else {**dotenv_values(root / ".env", interpolate=False), **os.environ}
        self.policy_dir = root / "data" / "private" / "gateway_policy"
        self.runs = root / "data" / "private" / "gateway_runs"
        self.accounts = {row["email"].lower(): row for row in self.config["accounts"]}

    # Sessions ---------------------------------------------------------------------------------------------------

    def _key(self) -> bytes:
        key = self.env.get(self.config["session_key_env"]) or ""
        if len(key) < 32:
            raise GatewayError("Máy chủ chưa cấu hình khóa phiên (GATEWAY_SESSION_KEY trong .env, ít nhất 32 ký tự).", 503)
        return key.encode("utf-8")

    def sign(self, account: dict) -> str:
        expires = _now() + timedelta(hours=self.config["session_hours"])
        payload = _b64(json.dumps({"email": account["email"], "role": account["role"], "exp": int(expires.timestamp())},
                                  sort_keys=True, separators=(",", ":")).encode("utf-8"))
        return payload + "." + _b64(hmac.new(self._key(), payload.encode("ascii"), hashlib.sha256).digest())

    def session(self, request: Request) -> dict:
        token = request.cookies.get(COOKIE, "")
        payload, _, signature = token.partition(".")
        if not payload or not signature:
            raise GatewayError("Bạn chưa đăng nhập.", 401)
        expected = _b64(hmac.new(self._key(), payload.encode("ascii"), hashlib.sha256).digest())
        if not hmac.compare_digest(expected, signature):
            raise GatewayError("Phiên đăng nhập không hợp lệ. Hãy đăng nhập lại.", 401)
        try:
            claims = json.loads(_unb64(payload))
        except ValueError as error:
            raise GatewayError("Phiên đăng nhập không hợp lệ. Hãy đăng nhập lại.", 401) from error
        account = self.accounts.get(str(claims.get("email", "")).lower())
        if account is None or account["role"] != claims.get("role") or claims.get("exp", 0) < _now().timestamp():
            raise GatewayError("Phiên đăng nhập đã hết hạn. Hãy đăng nhập lại.", 401)
        return account

    def login(self, email: str, password: str) -> dict:
        self._key()
        account = self.accounts.get(email.strip().lower())
        stored = (self.env.get(account["password_env"]) or "") if account else ""
        # Compare even when the account is unknown, so timing does not tell which e-mails exist.
        matched = hmac.compare_digest(hashlib.sha256(password.encode("utf-8")).digest(),
                                      hashlib.sha256((stored or secrets.token_hex(16)).encode("utf-8")).digest())
        if account is None or not stored or not matched:
            raise GatewayError("Sai email hoặc mật khẩu.", 401)
        return account

    # Policy and settings ----------------------------------------------------------------------------------------

    def settings(self) -> Settings:
        threshold = PERCENT_THRESHOLD
        path = self.policy_dir / "policy.json"
        if path.is_file():
            threshold = json.loads(path.read_bytes()).get("full_mask_threshold", PERCENT_THRESHOLD)
        try:
            return Settings(seed=self.config["public_kg"]["seed"], exposure=self.config["public_kg"]["exposure"],
                            two_key=self.config["two_key"]["version"],
                            corpus_label=self.config["two_key"]["corpus_label"], threshold=threshold)
        except ValueError as error:
            raise GatewayError(f"Chính sách trên máy chủ không hợp lệ: {error}", 503) from error

    def approved(self, kind: str) -> bytes:
        path = self.policy_dir / kind / "quan_he.csv"
        if not path.is_file():
            raise GatewayError("Chưa có chính sách quan hệ đã duyệt cho loại dữ liệu này. Liên hệ Bảo vệ dữ liệu.", 503)
        return path.read_bytes()

    # Runs -------------------------------------------------------------------------------------------------------

    def run_folder(self, run_id: str, account: dict) -> tuple[Path, dict]:
        folder = self.runs / run_id
        record = folder / "run.json"
        if not RUN_ID.fullmatch(run_id) or not record.is_file():
            raise GatewayError("Không tìm thấy lần kiểm định.", 404)
        run = json.loads(record.read_bytes())
        if run["account"] != account["email"]:
            raise GatewayError("Không tìm thấy lần kiểm định.", 404)
        return folder, run

    def save_run(self, folder: Path, run: dict) -> None:
        temporary = folder / "run.json.tmp"
        temporary.write_text(json.dumps(run, ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(folder / "run.json")

    def inputs(self, folder: Path) -> dict[str, bytes]:
        return {name: (folder / "input" / name).read_bytes() for name in FILES}


def public(result: dict, run_id: str) -> dict:
    """What the portal receives: verdict, reasons, aggregates and `ANO_` keys."""
    body = {"run_id": run_id, "kind": result["kind"], "stage": result["stage"], "passed": result["passed"],
            "result": "Đạt" if result["passed"] else "Chưa đạt", "reasons": result["reasons"],
            "metrics": result["metrics"], "exposed": result["exposed"], "exposed_count": len(result["exposed"]),
            "seconds": result["seconds"]}
    if "steps" in result:
        body["steps"] = result["steps"]
    return body


def same_site(request: Request) -> None:
    origin = request.headers.get("origin")
    if origin and urlsplit(origin).netloc != request.headers.get("host"):
        raise GatewayError("Yêu cầu phải đến từ chính trang Gateway.", 403)
    if request.headers.get("sec-fetch-site") == "cross-site":
        raise GatewayError("Yêu cầu phải đến từ chính trang Gateway.", 403)


def create_gateway_router(root: Path, *, config: dict | None = None, env: dict | None = None) -> APIRouter:
    gateway = Gateway(root, config, env)
    router = APIRouter(prefix="/api/gateway")
    limits = gateway.config["limits"]

    def failure(error: GatewayError) -> JSONResponse:
        return JSONResponse({"detail": str(error), **error.extra}, status_code=error.status_code, headers=NO_STORE)

    @router.post("/login")
    def login(payload: LoginRequest, request: Request):
        try:
            same_site(request)
            account = gateway.login(payload.email, payload.password)
            token = gateway.sign(account)
        except GatewayError as error:
            return failure(error)
        response = JSONResponse({key: account[key] for key in ("email", "name", "dept", "role")}, headers=NO_STORE)
        response.set_cookie(COOKIE, token, max_age=gateway.config["session_hours"] * 3600, httponly=True,
                            samesite="strict", secure=bool(gateway.config.get("cookie_secure")), path="/")
        return response

    @router.post("/logout")
    def logout(request: Request):
        try:
            same_site(request)
        except GatewayError as error:
            return failure(error)
        response = JSONResponse({"signed_out": True}, headers=NO_STORE)
        response.delete_cookie(COOKIE, path="/", httponly=True, samesite="strict")
        return response

    @router.get("/me")
    def me(request: Request):
        try:
            account = gateway.session(request)
        except GatewayError as error:
            return failure(error)
        return JSONResponse({key: account[key] for key in ("email", "name", "dept", "role")}, headers=NO_STORE)

    async def uploaded(request: Request) -> tuple[str, dict[str, bytes]]:
        length = request.headers.get("content-length")
        if length is None or not length.isdigit():
            raise GatewayError("Thiếu độ dài yêu cầu (Content-Length).", 411)
        if int(length) > limits["request_bytes"]:
            raise GatewayError(f"Tổng dung lượng tải lên vượt {limits['request_bytes'] // 1_000_000} MB.", 413)
        try:
            form = await request.form(max_files=len(FIELDS), max_fields=len(FIELDS) + 1)
        except Exception as error:  # malformed multipart or too many parts
            raise GatewayError("Không đọc được dữ liệu tải lên (multipart).", 400) from error
        kind = form.get("kind")
        if kind not in KINDS:
            raise GatewayError("Chọn loại dữ liệu: nhay_cam hoặc che_het.", 422)
        files = {}
        for field, name in FIELDS.items():
            item = form.get(field)
            if not isinstance(item, UploadFile):
                raise GatewayError(f"Thiếu file {name}.", 422)
            content = await item.read(limits["file_bytes"] + 1)
            if len(content) > limits["file_bytes"]:
                raise GatewayError(f"File {name} vượt {limits['file_bytes'] // 1_000_000} MB.", 413)
            if not content:
                raise GatewayError(f"File {name} trống.", 422)
            files[name] = content
        await form.close()
        return kind, files

    @router.post("/audit")
    async def run_audit(request: Request):
        try:
            same_site(request)
            account = gateway.session(request)
            kind, files = await uploaded(request)
            settings = gateway.settings()
            approved = gateway.approved(kind)
            try:
                inputs = await run_in_threadpool(read_upload, files, kind, approved, settings)
            except PolicyMismatch as error:
                raise GatewayError(str(error), 422, error="policy", differences=error.differences) from error
            except ValueError as error:
                raise GatewayError(str(error), 422, error="format") from error
            result = await run_in_threadpool(audit, inputs, settings)
        except GatewayError as error:
            return failure(error)
        run_id = secrets.token_hex(16)
        folder = gateway.runs / run_id
        (folder / "input").mkdir(parents=True)
        for name, content in files.items():
            (folder / "input" / name).write_bytes(content)
        gateway.save_run(folder, {
            "run_id": run_id, "account": account["email"], "created_at": _now().isoformat(timespec="seconds"),
            "kind": kind, "settings": settings.__dict__,
            "files": {name: {"bytes": len(content), "sha256": hashlib.sha256(content).hexdigest()}
                      for name, content in files.items()},
            "policy_sha256": hashlib.sha256(approved).hexdigest(), "audit": result, "fix": None, "exports": []})
        return JSONResponse(public(result, run_id), headers=NO_STORE)

    @router.post("/runs/{run_id}/fix")
    async def run_fix(run_id: str, request: Request):
        try:
            same_site(request)
            account = gateway.session(request)
            folder, run = gateway.run_folder(run_id, account)
            settings = gateway.settings()
            files = gateway.inputs(folder)
            try:
                inputs = await run_in_threadpool(read_upload, files, run["kind"], gateway.approved(run["kind"]), settings)
            except ValueError as error:
                raise GatewayError(f"Chính sách đã đổi từ lúc kiểm định, hãy kiểm định lại. {error}", 409) from error
            result, fixed = await run_in_threadpool(fix, inputs, settings)
        except GatewayError as error:
            return failure(error)
        (folder / EXPORT_NAME).write_bytes(fixed_draft(fixed))
        run["fix"] = {**result, "at": _now().isoformat(timespec="seconds"), "settings": settings.__dict__}
        gateway.save_run(folder, run)
        return JSONResponse(public(result, run_id), headers=NO_STORE)

    @router.get("/runs/{run_id}/export")
    def run_export(run_id: str, request: Request):
        try:
            account = gateway.session(request)
            folder, run = gateway.run_folder(run_id, account)
            if not run.get("fix") or not run["fix"]["passed"]:
                raise GatewayError("Chỉ xuất được khi kết quả sau Fix là Đạt.", 409)
        except GatewayError as error:
            return failure(error)
        content = (folder / EXPORT_NAME).read_bytes()
        run["exports"].append({"at": _now().isoformat(timespec="seconds"), "account": account["email"],
                               "sha256": hashlib.sha256(content).hexdigest()})
        gateway.save_run(folder, run)
        return Response(content, media_type="text/tab-separated-values; charset=utf-8", headers={
            **NO_STORE, "Content-Disposition": f'attachment; filename="{EXPORT_NAME}"'})

    return router

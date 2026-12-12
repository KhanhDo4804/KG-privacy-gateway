"""Gateway employee portal API: minimal sign-in, audit of four uploaded files, Fix and export.

- Accounts come from `gateway_config.json`; each password and the session key are read from `.env` (never committed).
  The session is an HttpOnly cookie signed with HMAC-SHA256 and carries the e-mail, role and expiry.
- Uploaded files, results, the account and the time are kept in `data/private/gateway_runs/<run_id>/`.
- The approved relation policy per kind is `data/private/gateway_policy/<kind>/quan_he.csv`; the fully masked
  threshold is `data/private/gateway_policy/policy.json` (default 0.09). The client never sends either.
- Responses carry aggregates and `ANO_` keys only: never mapping rows, employee codes, public profiles, original
  facts, violation paths or the answer key.
- Every sign-in, audit, Fix, export and admin view of a person is appended to `data/private/gateway_log.jsonl`
  (time, account, action, run_id; never answer content).
- The approved policy (threshold, relation table per kind, version) is `audit_demo/gateway_policy.PolicyStore`; every
  run keeps the policy version it used, and Fix refuses (409) once the policy has changed since the audit.
- After a Fix that still fails, the employee may ask for an exception; once the admin approves it, the fixed draft can be
  exported, marked as an exception in its file name and first line.
- `/api/gateway/admin/*` is for the admin role only; a user gets 404. The one exception to the rule above is
  `/admin/runs/{id}/people/{ano}`: evidence of one key with employee codes (never names), logged on every view,
  `Cache-Control: no-store`, no CSV export (AGENTS.md).
"""
from __future__ import annotations

import base64
from collections import OrderedDict
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import threading
from urllib.parse import urlsplit

from dotenv import dotenv_values
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field
from typing import Literal
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile

from company_rag.v3_dataset import ROOT as REPO_ROOT
from risk_engine.export_gateway import FILES, KINDS, parse_inputs
from risk_engine.full_mask_ladder import PERCENT_THRESHOLD
from risk_engine.gateway_audit import PolicyMismatch, Settings, audit, fix, fixed_draft, read_upload
from risk_engine.gateway_people import people_index
from risk_engine.gateway_public_kg import public_kg_view

from .gateway_policy import PolicyError, PolicyStore

CONFIG = Path(__file__).with_name("gateway_config.json")
COOKIE = "gw_session"
FIELDS = {"ban_nhap": "ban_nhap.tsv", "kg_goc": "kg_goc.tsv", "anh_xa": "anh_xa.tsv", "quan_he": "quan_he.csv"}
RUN_ID = re.compile(r"[0-9a-f]{32}")
NO_STORE = {"Cache-Control": "no-store"}
EXPORT_NAME = "ban_nhap_da_sua.tsv"
EXCEPTION_NAME = "ban_nhap_da_sua_ngoai_le.tsv"
ANO_KEY = re.compile(r"ANO_\d{5}")
STAGES = ("audit", "fix")
LADDER_REFERENCE = REPO_ROOT / "reports" / "v3" / "full_mask_gate_percent.json"
NOT_FOUND = "Không tìm thấy."
STATUSES = ("exported", "fix_passed", "audit_passed", "waiting_fix", "fix_failed", "exception_pending",
            "exception_approved", "exception_rejected")


class GatewayError(Exception):
    def __init__(self, message: str, status_code: int = 400, **extra):
        super().__init__(message)
        self.status_code, self.extra = status_code, extra


class PolicyUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int
    threshold: float | None = None
    relations: dict[str, list[dict[str, str]]] | None = None


class ExceptionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: str = Field(min_length=10, max_length=1000)


class ExceptionDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["approve", "reject"]
    note: str = Field(default="", max_length=1000)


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
        self.log_path = root / "data" / "private" / "gateway_log.jsonl"
        self.policy = PolicyStore(self.policy_dir)
        self.accounts = {row["email"].lower(): row for row in self.config["accounts"]}
        self._log_lock = threading.Lock()
        self._people: OrderedDict = OrderedDict()
        self._people_lock = threading.Lock()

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
        threshold = self.policy.threshold()
        try:
            return Settings(seed=self.config["public_kg"]["seed"], exposure=self.config["public_kg"]["exposure"],
                            two_key=self.config["two_key"]["version"],
                            corpus_label=self.config["two_key"]["corpus_label"], threshold=threshold)
        except ValueError as error:
            raise GatewayError(f"Chính sách trên máy chủ không hợp lệ: {error}", 503) from error

    def approved(self, kind: str) -> bytes:
        content = self.policy.approved(kind)
        if content is None:
            raise GatewayError("Chưa có chính sách quan hệ đã duyệt cho loại dữ liệu này. Liên hệ Bảo vệ dữ liệu.", 503)
        return content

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

    def admin_run(self, run_id: str) -> tuple[Path, dict]:
        """Any account's run, for the admin portal."""
        folder = self.runs / run_id
        record = folder / "run.json"
        if not RUN_ID.fullmatch(run_id) or not record.is_file():
            raise GatewayError("Không tìm thấy lần kiểm định.", 404)
        return folder, json.loads(record.read_bytes())

    def all_runs(self) -> list[dict]:
        if not self.runs.is_dir():
            return []
        runs = []
        for record in self.runs.glob("*/run.json"):
            if RUN_ID.fullmatch(record.parent.name):
                runs.append(json.loads(record.read_bytes()))
        return sorted(runs, key=lambda run: (run["created_at"], run["run_id"]), reverse=True)

    def people(self, run_id: str, run: dict, folder: Path, stage: str):
        """Scoring index of one run and stage; the last four are kept in memory."""
        key = (run_id, stage)
        with self._people_lock:
            if key in self._people:
                self._people.move_to_end(key)
                return self._people[key]
        result = run[stage]
        settings = Settings(**result["settings"]) if stage == "fix" else Settings(**run["settings"])
        inputs = parse_inputs(self.inputs(folder), run["kind"], seed=settings.seed, corpus=settings.corpus_label,
                              two_key=settings.two_key)
        index = people_index(inputs, settings, stage, [step["step"] for step in result.get("steps", [])])
        with self._people_lock:
            self._people[key] = index
            while len(self._people) > 4:
                self._people.popitem(last=False)
        return index

    # Log --------------------------------------------------------------------------------------------------------

    def log(self, account: str, role: str | None, action: str, run_id: str | None = None, **detail) -> None:
        """Append one line. Callers pass only actions, codes of the run and `ANO_` keys: never answer content."""
        entry = {"at": _now().isoformat(timespec="seconds"), "account": account[:120], "role": role,
                 "action": action, "run_id": run_id, **detail}
        line = json.dumps(entry, ensure_ascii=False, sort_keys=True) + "\n"
        with self._log_lock:
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
            with self.log_path.open("a", encoding="utf-8", newline="\n") as handle:
                handle.write(line)

    def read_log(self) -> list[dict]:
        if not self.log_path.is_file():
            return []
        with self._log_lock:
            lines = self.log_path.read_text(encoding="utf-8").splitlines()
        return [json.loads(line) for line in lines if line.strip()]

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


def _brief(result: dict | None) -> dict | None:
    """Gate numbers of one stage for the admin lists: aggregates only."""
    if result is None:
        return None
    metrics = result["metrics"]
    keep = ("strongest", "hits", "subjects", "rate", "wilson_95", "violations", "schema_flags", "threshold",
            "queries", "retained_ordinary_fraction", "median_relative_error", "exposure")
    return {"passed": result["passed"], "result": "Đạt" if result["passed"] else "Chưa đạt",
            "metrics": {key: metrics[key] for key in keep if key in metrics},
            "exposed_count": len(result["exposed"]), "seconds": result["seconds"],
            "steps": [step["step"] for step in result.get("steps", [])] or None}


def status_of(run: dict) -> str:
    if run.get("exports"):
        return "exported"
    exception = (run.get("exception") or {}).get("status")
    if exception:
        return f"exception_{exception}"
    if run.get("fix"):
        return "fix_passed" if run["fix"]["passed"] else "fix_failed"
    return "audit_passed" if run["audit"]["passed"] else "waiting_fix"


def account_view(gateway: "Gateway", email: str) -> dict:
    account = gateway.accounts.get(email.lower())
    if account is None:
        return {"email": email, "name": email, "dept": "", "role": None}
    return {key: account[key] for key in ("email", "name", "dept", "role")}


def run_summary(gateway: "Gateway", run: dict) -> dict:
    exports = run.get("exports") or []
    return {"run_id": run["run_id"], "created_at": run["created_at"], "kind": run["kind"],
            "account": account_view(gateway, run["account"]), "status": status_of(run),
            "audit": _brief(run["audit"]), "fix": _brief(run.get("fix")),
            "exports": len(exports), "last_export": exports[-1]["at"] if exports else None,
            "policy_version": run.get("policy_version", 1), "exception": exception_view(run.get("exception"))}


def exception_view(exception: dict | None) -> dict | None:
    if not exception:
        return None
    return {key: exception.get(key) for key in ("status", "reason", "requested_at", "account", "decided_at", "decided_by", "note")}


def run_detail(gateway: "Gateway", run: dict) -> dict:
    """Everything the admin run page shows: gate numbers before and after Fix and the nine-method aggregates."""
    def stage(result):
        if result is None:
            return None
        return {**_brief(result), "reasons": result["reasons"], "metrics": result["metrics"],
                "methods": result.get("methods"), "exposed": result["exposed"],
                "reference_random_2hop": result.get("reference_random_2hop"),
                "steps": [{key: step[key] for key in ("step", "label", "changed", "passed")} | {"metrics": step["metrics"]}
                          for step in result.get("steps", [])] or None,
                "at": result.get("at")}
    return {**run_summary(gateway, run), "settings": run["settings"],
            "files": {name: {"bytes": value["bytes"]} for name, value in run["files"].items()},
            "audit": stage(run["audit"]), "fix": stage(run.get("fix"))}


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
            if error.status_code == 401:
                gateway.log(payload.email.strip().lower(), None, "login_failed")
            return failure(error)
        gateway.log(account["email"], account["role"], "login")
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
        try:
            account = gateway.session(request)
            gateway.log(account["email"], account["role"], "logout")
        except GatewayError:
            pass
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
                gateway.log(account["email"], account["role"], "audit_rejected", kind=kind, error="policy")
                raise GatewayError(str(error), 422, error="policy", differences=error.differences) from error
            except ValueError as error:
                gateway.log(account["email"], account["role"], "audit_rejected", kind=kind, error="format")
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
            "policy_sha256": hashlib.sha256(approved).hexdigest(), "policy_version": gateway.policy.version(),
            "audit": result, "fix": None, "exports": []})
        gateway.log(account["email"], account["role"], "audit", run_id, kind=kind,
                    result="Đạt" if result["passed"] else "Chưa đạt")
        return JSONResponse(public(result, run_id), headers=NO_STORE)

    @router.post("/runs/{run_id}/fix")
    async def run_fix(run_id: str, request: Request):
        try:
            same_site(request)
            account = gateway.session(request)
            folder, run = gateway.run_folder(run_id, account)
            version = gateway.policy.version()
            if run.get("policy_version") is not None and run["policy_version"] != version:
                raise GatewayError(f"Chính sách đã đổi từ phiên bản {run['policy_version']} sang {version} từ lúc kiểm định, "
                                   "hãy kiểm định lại.", 409)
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
        run["fix"] = {**result, "at": _now().isoformat(timespec="seconds"), "settings": settings.__dict__,
                      "policy_version": version}
        gateway.save_run(folder, run)
        with gateway._people_lock:
            gateway._people.pop((run_id, "fix"), None)
        gateway.log(account["email"], account["role"], "fix", run_id, kind=run["kind"],
                    result="Đạt" if result["passed"] else "Chưa đạt", steps=[step["step"] for step in result["steps"]])
        return JSONResponse(public(result, run_id), headers=NO_STORE)

    @router.get("/runs/{run_id}/export")
    def run_export(run_id: str, request: Request):
        try:
            account = gateway.session(request)
            folder, run = gateway.run_folder(run_id, account)
            exception = run.get("exception") or {}
            by_exception = bool(run.get("fix")) and not run["fix"]["passed"] and exception.get("status") == "approved"
            if not run.get("fix") or not (run["fix"]["passed"] or by_exception):
                raise GatewayError("Chỉ xuất được khi kết quả sau Fix là Đạt, hoặc khi ngoại lệ đã được duyệt.", 409)
        except GatewayError as error:
            return failure(error)
        content = (folder / EXPORT_NAME).read_bytes()
        name = EXPORT_NAME
        if by_exception:
            name = EXCEPTION_NAME
            header = (f"# XUẤT THEO NGOẠI LỆ: bản này CHƯA ĐẠT cổng phát hành. Lần kiểm định {run_id}, "
                      f"duyệt bởi {exception['decided_by']} lúc {exception['decided_at']}.\n")
            content = header.encode("utf-8") + content
        run["exports"].append({"at": _now().isoformat(timespec="seconds"), "account": account["email"],
                               "sha256": hashlib.sha256(content).hexdigest(), "exception": by_exception})
        gateway.save_run(folder, run)
        gateway.log(account["email"], account["role"], "export", run_id, kind=run["kind"], file=name,
                    exception=by_exception)
        return Response(content, media_type="text/tab-separated-values; charset=utf-8", headers={
            **NO_STORE, "Content-Disposition": f'attachment; filename="{name}"'})

    # Exceptions (employee side) -------------------------------------------------------------------------------------

    @router.post("/runs/{run_id}/exception")
    def request_exception(run_id: str, payload: ExceptionRequest, request: Request):
        try:
            same_site(request)
            account = gateway.session(request)
            folder, run = gateway.run_folder(run_id, account)
            if not run.get("fix") or run["fix"]["passed"]:
                raise GatewayError("Chỉ gửi yêu cầu ngoại lệ khi sau Fix vẫn Chưa đạt.", 409)
            current = (run.get("exception") or {}).get("status")
            if current in ("pending", "approved"):
                raise GatewayError("Lần kiểm định này đã có yêu cầu ngoại lệ đang chờ hoặc đã duyệt.", 409)
        except GatewayError as error:
            return failure(error)
        if run.get("exception"):
            run.setdefault("exception_history", []).append(run["exception"])
        run["exception"] = {"status": "pending", "reason": payload.reason.strip(), "account": account["email"],
                            "requested_at": _now().isoformat(timespec="seconds"), "decided_at": None,
                            "decided_by": None, "note": None}
        gateway.save_run(folder, run)
        gateway.log(account["email"], account["role"], "exception_request", run_id, kind=run["kind"])
        return JSONResponse(exception_view(run["exception"]), headers=NO_STORE)

    @router.get("/runs/{run_id}/exception")
    def exception_status(run_id: str, request: Request):
        try:
            account = gateway.session(request)
            _, run = gateway.run_folder(run_id, account)
        except GatewayError as error:
            return failure(error)
        return JSONResponse(exception_view(run.get("exception")) or {"status": None}, headers=NO_STORE)

    # Current policy (read-only for every signed-in account) --------------------------------------------------------

    @router.get("/policy")
    def current_policy(request: Request):
        try:
            gateway.session(request)
        except GatewayError as error:
            return failure(error)
        body = gateway.policy.read()
        body.pop("editable", None)
        return JSONResponse(body, headers=NO_STORE)

    @router.get("/policy/{kind}/quan_he.csv")
    def policy_csv(kind: str, request: Request):
        try:
            gateway.session(request)
            if kind not in KINDS:
                raise GatewayError(NOT_FOUND, 404)
            content = gateway.approved(kind)
        except GatewayError as error:
            return failure(error)
        return Response(content, media_type="text/csv; charset=utf-8", headers={
            **NO_STORE, "Content-Disposition": 'attachment; filename="quan_he.csv"'})

    # Admin portal ---------------------------------------------------------------------------------------------------

    def admin(request: Request) -> dict:
        account = gateway.session(request)
        if account["role"] != "admin":
            raise GatewayError(NOT_FOUND, 404)
        return account

    def ok(body) -> JSONResponse:
        return JSONResponse(body, headers=NO_STORE)

    @router.get("/admin/summary")
    def admin_summary(request: Request):
        try:
            admin(request)
            settings = gateway.settings()
        except GatewayError as error:
            return failure(error)
        runs = gateway.all_runs()
        by_kind = {}
        for kind in KINDS:
            chosen = [run for run in runs if run["kind"] == kind]
            final = [run.get("fix") or run["audit"] for run in chosen]
            by_kind[kind] = {
                "runs": len(chosen), "passed": sum(result["passed"] for result in final),
                "failed": sum(not result["passed"] for result in final),
                "audit_passed": sum(run["audit"]["passed"] for run in chosen),
                "fixed": sum(run.get("fix") is not None for run in chosen),
                "exported": sum(bool(run.get("exports")) for run in chosen),
                "status": {status: sum(status_of(run) == status for run in chosen)
                           for status in STATUSES}}
        return ok({"runs": len(runs), "accounts": len({run["account"] for run in runs}), "by_kind": by_kind,
                   "exceptions_pending": sum((run.get("exception") or {}).get("status") == "pending" for run in runs),
                   "recent": [run_summary(gateway, run) for run in runs[:8]],
                   "settings": {"threshold": settings.threshold, "seed": settings.seed, "exposure": settings.exposure,
                                "two_key": settings.two_key}})

    @router.get("/admin/runs")
    def admin_runs(request: Request):
        try:
            admin(request)
        except GatewayError as error:
            return failure(error)
        return ok({"runs": [run_summary(gateway, run) for run in gateway.all_runs()]})

    @router.get("/admin/runs/{run_id}")
    def admin_run(run_id: str, request: Request):
        try:
            admin(request)
            _, run = gateway.admin_run(run_id)
        except GatewayError as error:
            return failure(error)
        return ok(run_detail(gateway, run))

    @router.get("/admin/runs/{run_id}/people/{target}")
    async def admin_person(run_id: str, target: str, request: Request, stage: str = "audit"):
        try:
            account = admin(request)
            folder, run = gateway.admin_run(run_id)
            if stage not in STAGES or run.get(stage) is None or not ANO_KEY.fullmatch(target):
                raise GatewayError(NOT_FOUND, 404)
            index = await run_in_threadpool(gateway.people, run_id, run, folder, stage)
            try:
                detail = await run_in_threadpool(index.person, target, run[stage]["metrics"]["strongest"])
            except KeyError as error:
                raise GatewayError(NOT_FOUND, 404) from error
        except GatewayError as error:
            return failure(error)
        gateway.log(account["email"], account["role"], "view_person", run_id, target=target, stage=stage)
        return ok({"run_id": run_id, "kind": run["kind"], "stage": stage, **detail,
                   "note": "Điểm và độ chênh không phải xác suất. Giá trị chung không chứng minh hai node là một người."})

    @router.get("/admin/log")
    def admin_log(request: Request, offset: int = 0, limit: int = 50):
        try:
            admin(request)
            if offset < 0 or not 1 <= limit <= 200:
                raise GatewayError("offset phải ≥ 0 và limit từ 1 đến 200.", 422)
        except GatewayError as error:
            return failure(error)
        entries = gateway.read_log()[::-1]
        names = {email: account["name"] for email, account in gateway.accounts.items()}
        items = [{**entry, "name": names.get(str(entry.get("account", "")).lower())}
                 for entry in entries[offset:offset + limit]]
        return ok({"total": len(entries), "offset": offset, "limit": limit, "items": items})

    @router.get("/admin/reference/full-mask-ladder")
    def admin_ladder(request: Request):
        try:
            admin(request)
            if not LADDER_REFERENCE.is_file():
                raise GatewayError("Chưa có số tham khảo của thang Fix (reports/v3/full_mask_gate_percent.json).", 503)
        except GatewayError as error:
            return failure(error)
        return ok({"source": "reports/v3/full_mask_gate_percent.json",
                   "note": "Số tính sẵn của bộ demo Minh Hòa (Phase FM), chỉ để tham khảo; không phải kết quả của lần "
                           "kiểm định nào trên Gateway.",
                   "reference": json.loads(LADDER_REFERENCE.read_bytes())})

    @router.get("/admin/policy")
    def admin_policy(request: Request):
        try:
            admin(request)
        except GatewayError as error:
            return failure(error)
        names = {email: account["name"] for email, account in gateway.accounts.items()}
        history = [{**entry, "name": names.get(str(entry.get("account", "")).lower())}
                   for entry in gateway.read_log() if entry["action"] == "policy_change"][::-1][:20]
        return ok({**gateway.policy.read(), "history": history})

    @router.put("/admin/policy")
    def admin_policy_update(payload: PolicyUpdate, request: Request):
        try:
            same_site(request)
            account = admin(request)
            before = gateway.policy.version()
            policy, changes = gateway.policy.update(payload.version, payload.threshold, payload.relations, account["email"])
        except PolicyError as error:
            return failure(GatewayError(str(error), error.status_code))
        except GatewayError as error:
            return failure(error)
        if changes:
            gateway.log(account["email"], account["role"], "policy_change", None, version_from=before,
                        version_to=policy["version"], changes=[change["text"] for change in changes])
        return ok({**policy, "changes": changes})

    @router.get("/admin/exceptions")
    def admin_exceptions(request: Request):
        try:
            admin(request)
        except GatewayError as error:
            return failure(error)
        runs = [run_summary(gateway, run) for run in gateway.all_runs() if run.get("exception")]
        order = {"pending": 0, "approved": 1, "rejected": 2}
        runs.sort(key=lambda run: (order.get(run["exception"]["status"], 3), run["exception"]["requested_at"] or ""))
        return ok({"pending": sum(run["exception"]["status"] == "pending" for run in runs), "exceptions": runs})

    @router.post("/admin/exceptions/{run_id}")
    def admin_decide(run_id: str, payload: ExceptionDecision, request: Request):
        try:
            same_site(request)
            account = admin(request)
            folder, run = gateway.admin_run(run_id)
            if (run.get("exception") or {}).get("status") != "pending":
                raise GatewayError("Không có yêu cầu ngoại lệ đang chờ cho lần kiểm định này.", 409)
        except GatewayError as error:
            return failure(error)
        approved = payload.decision == "approve"
        run["exception"].update({"status": "approved" if approved else "rejected", "note": payload.note.strip(),
                                 "decided_at": _now().isoformat(timespec="seconds"), "decided_by": account["email"]})
        gateway.save_run(folder, run)
        gateway.log(account["email"], account["role"], "exception_approve" if approved else "exception_reject", run_id,
                    kind=run["kind"], note=payload.note.strip()[:300])
        return ok(run_summary(gateway, run))

    @router.get("/admin/public-kg")
    async def admin_public_kg(request: Request, exposure: str | None = None, focus: str | None = None, limit: int = 150):
        try:
            admin(request)
            settings = gateway.settings()
            try:
                view = await run_in_threadpool(public_kg_view, settings.seed, exposure or settings.exposure, focus, limit)
            except KeyError as error:
                raise GatewayError("Không có node này trong KG công khai.", 404) from error
            except ValueError as error:
                raise GatewayError(str(error), 422) from error
        except GatewayError as error:
            return failure(error)
        return ok({**view, "main_exposure": settings.exposure})

    return router

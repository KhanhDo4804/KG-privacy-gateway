"""Gateway employee portal API: sign-in, audit of three uploaded files, Fix and export.

- PostgreSQL keeps accounts and salted password hashes, run metadata, exceptions and the audit log.
  The file backend uses `gateway_config.json` and credentials from `.env`. The session key stays in `.env`.
  The session is an HttpOnly cookie signed with HMAC-SHA256 and carries the e-mail, role and expiry.
- Uploaded files remain in `data/private/gateway_runs/<run_id>/`. The file backend holds `run.json` there as well.
- Fully masked drafts use a direct, authenticated TSV transform. Only the change count goes to the log.
- Audit and Fix responses carry aggregates, `ANO_` keys and the people correctly identified at that stage.
  The uploader also sees the ordinary fields each person shares with the predicted profile.
  The fixed TSV for the two-key draft retains its named nodes and is served separately.
- The log holds action metadata. In file mode it appends to `data/private/gateway_log.jsonl`.
- The approved policy (relation table per kind, version) is `audit_demo/gateway_policy.PolicyStore`; every
  run keeps the policy version it used, and Fix refuses (409) once the policy has changed since the audit.
- After a Fix that still fails, the employee may ask for an exception; once the admin approves it, the fixed draft can be
  exported, marked as an exception in its file name and first line.
- `/api/gateway/admin/*` is for the admin role only; a user gets 404.
  `/admin/runs/{id}/people/{ano}` returns evidence of one key with names and employee codes, logged on every view,
  `Cache-Control: no-store`, no CSV export (AGENTS.md).
"""
from __future__ import annotations

import base64
from collections import OrderedDict
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
import logging
import os
from pathlib import Path
import re
import secrets
from tempfile import NamedTemporaryFile
from functools import lru_cache
from unicodedata import normalize
import threading
from time import sleep
from urllib.parse import urlsplit

from dotenv import dotenv_values
from fastapi import APIRouter, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from fastapi.routing import APIRoute
from pydantic import BaseModel, ConfigDict, Field, field_validator
from typing import Literal
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile

from audit_storage.gateway import GatewayConflict, GatewayStorageError, GatewayStore, gateway_dsn, password_digest
from risk_engine.export_gateway import FILES, KINDS
from risk_engine.gateway_audit import (
    NameInValue, PolicyMismatch, Settings, audit, employee_names, exception_block, fix, fix_full_mask, fixed_draft, parse_upload,
    read_upload,
)
from risk_engine.policy_schema import DESCRIPTION_LIMIT, inspect_schema
from risk_engine.gateway_people import people_by_method, people_index

from .gateway_policy import HR_DOMAIN, PolicyError, PolicyStore
from .gateway_requests import (AUDITED, DRAFTING, OPEN, REJECTED, ApprovePolicy, ChooseDomain, RejectPolicy, ReviewRows,
                               approve_request, begin_draft, choose, edit_request, finish_draft, holds_draft, new_request,
                               outdated, propose, refresh, request_view, resume_draft)

CONFIG = Path(__file__).with_name("gateway_config.json")
COOKIE = "gw_session"
# The employee uploads three files. The fourth, quan_he.csv, is always the approved policy of the server (the employee
# only views it), so the relation labels that drive the scoring can never come from the client.
FIELDS = {"ban_nhap": "ban_nhap.tsv", "kg_goc": "kg_goc.tsv", "anh_xa": "anh_xa.tsv"}
POLICY_FIELD = "quan_he"
HISTORY_LIMIT = 100  # newest runs listed to an employee
RUN_ID = re.compile(r"[0-9a-f]{32}")
NO_STORE = {"Cache-Control": "no-store"}
EXPORT_NAME = "ban_nhap_da_sua.tsv"
EXCEPTION_NAME = "ban_nhap_da_sua_ngoai_le.tsv"
ANO_KEY = re.compile(r"ANO_\d{5}")
STAGES = ("audit", "fix")
NOT_FOUND = "Không tìm thấy."
STATUSES = ("exported", "fix_passed", "audit_passed", "waiting_fix", "fix_failed", "exception_pending",
            "exception_approved", "exception_rejected")


class GatewayError(Exception):
    def __init__(self, message: str, status_code: int = 400, **extra):
        super().__init__(message)
        self.status_code, self.extra = status_code, extra


class GatewayRoute(APIRoute):
    """Keep submitted fields and values out of validation errors."""

    def get_route_handler(self):
        handle = super().get_route_handler()

        async def route(request: Request):
            try:
                return await handle(request)
            except RequestValidationError:
                return JSONResponse({"detail": "Dữ liệu gửi lên chưa đúng định dạng."}, status_code=422,
                                    headers=NO_STORE)
            except GatewayConflict as error:
                return JSONResponse({"detail": str(error)}, status_code=409, headers=NO_STORE)
            except GatewayStorageError as error:
                return JSONResponse({"detail": str(error)}, status_code=503, headers=NO_STORE)

        return route


class PolicyUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int
    relations: list[dict[str, str]] | None = None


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


class EmployeeProfile(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=120)
    dept: str = Field(max_length=120)

    @field_validator("name", "dept", mode="before")
    @classmethod
    def trim(cls, value):
        return value.strip() if isinstance(value, str) else value


class EmployeeCreate(EmployeeProfile):
    email: str = Field(min_length=3, max_length=120, pattern=r"^[A-Za-z0-9][A-Za-z0-9_.@+-]+$")
    password: str = Field(min_length=8, max_length=200)


class EmployeeUpdate(EmployeeProfile):
    active: bool
    password: str | None = Field(default=None, min_length=8, max_length=200)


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
        self.policy_review_lock = threading.Lock()
        self.drafts: dict[str, threading.Thread] = {}  # request -> live draft thread of this process
        self._draft_slots = threading.Semaphore(2)
        self._file_accounts = {row["email"].lower(): row for row in self.config["accounts"]}
        dsn = gateway_dsn(root, env)
        self.store = GatewayStore(dsn) if dsn else None
        self._log_lock = threading.Lock()
        self._people: OrderedDict = OrderedDict()
        self._people_lock = threading.Lock()
        if self.policy.merged:
            # The merged table is already on disk; a log store that is not up yet must not stop the server.
            try:
                self.log("gateway", None, "policy_change", None, **self.policy.merged)
            except Exception:
                logging.getLogger(__name__).exception("Không ghi được nhật ký gộp chính sách: %s", self.policy.merged)

    # Sessions ---------------------------------------------------------------------------------------------------

    @property
    def accounts(self) -> dict:
        return self.store.accounts() if self.store else self._file_accounts

    def _key(self) -> bytes:
        key = self.env.get(self.config["session_key_env"]) or ""
        if len(key) < 32:
            raise GatewayError("Máy chủ chưa cấu hình khóa phiên (GATEWAY_SESSION_KEY trong .env, ít nhất 32 ký tự).", 503)
        return key.encode("utf-8")

    def sign(self, account: dict) -> str:
        expires = _now() + timedelta(hours=self.config["session_hours"])
        payload = _b64(json.dumps({"email": account["email"], "role": account["role"], "exp": int(expires.timestamp()),
                                  "version": account.get("session_version", 1)},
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
        email = str(claims.get("email", "")).lower()
        account = self.store.account(email) if self.store else self._file_accounts.get(email)
        if (account is None or account["role"] != claims.get("role") or claims.get("exp", 0) < _now().timestamp()
                or account.get("session_version", 1) != claims.get("version", 1)):
            raise GatewayError("Phiên đăng nhập đã hết hạn. Hãy đăng nhập lại.", 401)
        return account

    def login(self, email: str, password: str) -> dict:
        self._key()
        email = email.strip().lower()
        if self.store:
            account = self.store.account(email, credentials=True)
            salt = account.pop("password_salt") if account else None
            stored_hash = account.pop("password_hash") if account else None
            guess = password_digest(password, salt or bytes(16))
            matched = hmac.compare_digest(guess, stored_hash or bytes(32))
            if account is None or stored_hash is None or not matched:
                raise GatewayError("Sai tên đăng nhập hoặc mật khẩu.", 401)
            return account
        account = self._file_accounts.get(email)
        stored = (self.env.get(account["password_env"]) or "") if account else ""
        # Compare even when the account is unknown, so timing does not tell which e-mails exist.
        matched = hmac.compare_digest(hashlib.sha256(password.encode("utf-8")).digest(),
                                      hashlib.sha256((stored or secrets.token_hex(16)).encode("utf-8")).digest())
        if account is None or not stored or not matched:
            raise GatewayError("Sai tên đăng nhập hoặc mật khẩu.", 401)
        return account

    # Policy and settings ----------------------------------------------------------------------------------------

    def settings(self) -> Settings:
        try:
            return Settings(seed=self.config["seed"], two_key=self.config["two_key"]["version"],
                            corpus_label=self.config["two_key"]["corpus_label"])
        except ValueError as error:
            raise GatewayError(f"Chính sách trên máy chủ không hợp lệ: {error}", 503) from error

    def approved(self) -> bytes:
        content = self.policy.approved()
        if content is None:
            raise GatewayError("Chưa có chính sách quan hệ đã duyệt. Liên hệ Admin.", 503)
        return content

    # Runs -------------------------------------------------------------------------------------------------------

    def run_folder(self, run_id: str, account: dict) -> tuple[Path, dict]:
        folder, run = self.admin_run(run_id)
        if run["account"] != account["email"]:
            raise GatewayError("Không tìm thấy lần kiểm định.", 404)
        return folder, run

    def admin_run(self, run_id: str) -> tuple[Path, dict]:
        """Any account's run, for the admin portal."""
        if not RUN_ID.fullmatch(run_id):
            raise GatewayError("Không tìm thấy lần kiểm định.", 404)
        folder = self.runs / run_id
        if self.store:
            run = self.store.run(run_id)
        else:
            record = folder / "run.json"
            run = json.loads(record.read_bytes()) if record.is_file() else None
        if run is None or run["kind"] == "che_het":
            raise GatewayError("Không tìm thấy lần kiểm định.", 404)
        return folder, run

    def all_runs(self, account: str | None = None, *, policy_requests: bool = False) -> list[dict]:
        if self.store:
            return self.store.runs(account, policy_requests=policy_requests)
        if not self.runs.is_dir():
            return []
        runs = []
        for record in self.runs.glob("*/run.json"):
            if RUN_ID.fullmatch(record.parent.name):
                run = json.loads(record.read_bytes())
                included = "policy_request" in run if policy_requests else run.get("audit") is not None
                if included and run["kind"] != "che_het" and (account is None or run["account"] == account):
                    runs.append(run)
        return sorted(runs, key=lambda run: (run["created_at"], run["run_id"]), reverse=True)

    def history(self, account: str) -> tuple[list[dict], int]:
        if self.store:
            return self.store.history(account, HISTORY_LIMIT)
        mine = self.all_runs(account)
        return mine[:HISTORY_LIMIT], len(mine)

    def people(self, run_id: str, run: dict, folder: Path, stage: str):
        """Scoring index of one run and stage; the last four are kept in memory."""
        key = (run_id, stage)
        with self._people_lock:
            if key in self._people:
                self._people.move_to_end(key)
                return self._people[key]
        result = run[stage]
        settings = Settings.from_record(result["settings"]) if stage == "fix" else Settings.from_record(run["settings"])
        inputs = parse_upload(self.inputs(folder), run["kind"], settings)
        index = people_index(inputs, settings, stage)
        with self._people_lock:
            self._people[key] = index
            while len(self._people) > 4:
                self._people.popitem(last=False)
        return index

    # Log --------------------------------------------------------------------------------------------------------

    @staticmethod
    def event(account: str, role: str | None, action: str, run_id: str | None = None, **detail) -> dict:
        return {"at": _now().isoformat(timespec="seconds"), "account": account[:120], "role": role,
                "action": action, "run_id": run_id, **detail}

    def log(self, account: str, role: str | None, action: str, run_id: str | None = None, **detail) -> None:
        """Record action metadata without answer content."""
        self._write_log(self.event(account, role, action, run_id, **detail))

    def _write_log(self, entry: dict) -> None:
        if self.store:
            self.store.log(entry)
            return
        line = json.dumps(entry, ensure_ascii=False, sort_keys=True) + "\n"
        with self._log_lock:
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
            with self.log_path.open("a", encoding="utf-8", newline="\n") as handle:
                handle.write(line)

    def log_page(self, offset: int, limit: int, action: str | None = None) -> tuple[list[dict], int]:
        if self.store:
            return self.store.log_page(offset, limit, action)
        if not self.log_path.is_file():
            return [], 0
        with self._log_lock:
            lines = self.log_path.read_text(encoding="utf-8").splitlines()
        entries = [json.loads(line) for line in reversed(lines) if line.strip()]
        if action is not None:
            entries = [entry for entry in entries if entry["action"] == action]
        return entries[offset:offset + limit], len(entries)

    def save_run(self, folder: Path, run: dict, actor: dict, action: str, **detail) -> None:
        event = self.event(actor["email"], actor["role"], action, run["run_id"], kind=run["kind"], **detail)
        if self.store:
            self.store.save_run(run, event)
            return
        temporary = folder / "run.json.tmp"
        temporary.write_text(json.dumps(run, ensure_ascii=False, indent=2), encoding="utf-8")
        for attempt in range(20):
            try:
                temporary.replace(folder / "run.json")
                break
            except PermissionError:  # Windows refuses to replace a file that a history request is reading
                if attempt == 19:
                    raise
                sleep(0.05)
        self._write_log(event)

    # Policy drafts in the background ----------------------------------------------------------------------------

    def drafting(self, run_id: str) -> bool:
        thread = self.drafts.get(run_id)
        return thread is not None and thread.is_alive()

    def begin_draft(self, run: dict, actor: dict) -> str:
        """The caller holds `policy_review_lock`, saves the run, then calls `launch_draft`."""
        if run["policy_request"]["status"] == DRAFTING and self.drafting(run["run_id"]):
            raise GatewayError("LLM đang soạn nháp cho yêu cầu này. Chờ soạn xong rồi thao tác.", 409)
        return begin_draft(run["policy_request"], actor)

    def launch_draft(self, run_id: str, token: str) -> None:
        # A daemon thread, so a slow provider cannot keep the server from stopping; `resume_drafts` picks the request up.
        thread = threading.Thread(target=self._draft, args=(run_id, token), daemon=True, name=f"policy-draft-{run_id[:8]}")
        self.drafts[run_id] = thread
        thread.start()

    def _draft(self, run_id: str, token: str) -> None:
        with self._draft_slots:
            try:
                folder, run = self.admin_run(run_id)
                inspection = inspect_schema({name: (folder / "input" / name).read_bytes() for name in FIELDS.values()})
                draft = propose(run["policy_request"], inspection, self.policy)
                with self.policy_review_lock:
                    _, run = self.admin_run(run_id)
                    request = run["policy_request"]
                    if holds_draft(request, token):
                        actor = request["draft_job"]["actor"]
                        self.save_run(folder, run, actor, "policy_draft",
                                      **finish_draft(request, inspection, draft, self.policy))
            except Exception:  # the request stays `dang_soan_nhap`; the reviewer can rerun it once this thread ends
                logging.getLogger(__name__).exception("Không hoàn thành bản nháp chính sách của yêu cầu %s", run_id)
            finally:
                if self.drafts.get(run_id) is threading.current_thread():
                    del self.drafts[run_id]

    def resume_drafts(self) -> None:
        """At startup, restart drafts cut off by the previous shutdown, at most once per request. This does not use up a rerun."""
        failures = (GatewayStorageError, GatewayError, PolicyError, OSError, ValueError)
        try:
            runs = [run for run in self.all_runs(policy_requests=True) if run["policy_request"]["status"] == DRAFTING]
        except failures:
            logging.getLogger(__name__).exception("Không đọc được các bản nháp chính sách đang dở")
            return
        for run in runs:
            actor = run["policy_request"]["draft_job"]["actor"]
            try:
                with self.policy_review_lock:
                    token = resume_draft(run["policy_request"])
                    self.save_run(self.runs / run["run_id"], run, actor, "policy_draft_resume" if token else "policy_draft_failed")
                    if token:
                        self.launch_draft(run["run_id"], token)
            except failures:
                logging.getLogger(__name__).exception("Không soạn lại được nháp của yêu cầu %s", run["run_id"])

    def inputs(self, folder: Path) -> dict[str, bytes]:
        return {name: (folder / "input" / name).read_bytes() for name in FILES}

    def save_fixed_file(self, folder: Path, run: dict, content: bytes) -> None:
        if not self.store:
            (folder / EXPORT_NAME).write_bytes(content)
            return
        # Keep each version immutable so a concurrent Fix cannot change a file
        # referenced by an export that already read the run.
        digest = hashlib.sha256(content).hexdigest()
        target = folder / f"fixed-{digest}.tsv"
        with NamedTemporaryFile(dir=folder, prefix="fixed-", suffix=".tmp", delete=False) as handle:
            temporary = Path(handle.name)
            handle.write(content)
        try:
            temporary.replace(target)
        finally:
            temporary.unlink(missing_ok=True)
        run["fix"]["file_sha256"] = digest

    def exported_file(self, folder: Path, run: dict) -> bytes:
        digest = run["fix"].get("file_sha256")
        if digest and re.fullmatch(r"[0-9a-f]{64}", digest):
            path = folder / f"fixed-{digest}.tsv"
        elif digest:
            raise GatewayError("Thông tin file đã sửa không hợp lệ.", 409)
        else:
            path = folder / EXPORT_NAME
        try:
            content = path.read_bytes()
        except FileNotFoundError as error:
            raise GatewayError("Không tìm thấy file đã sửa của lần kiểm định.", 404) from error
        if digest and hashlib.sha256(content).hexdigest() != digest:
            raise GatewayError("File đã sửa không khớp kết quả kiểm định.", 409)
        return content


def public(result: dict, run_id: str) -> dict:
    """What the portal receives: verdict, reasons, aggregates and `ANO_` keys."""
    body = {"run_id": run_id, "kind": result["kind"], "stage": result["stage"], "passed": result["passed"],
            "result": "Đạt" if result["passed"] else "Chưa đạt", "reasons": result["reasons"],
            "metrics": result["metrics"], "exposed": result["exposed"], "exposed_count": len(result["exposed"]),
            "seconds": result["seconds"]}
    if "steps" in result:
        body["steps"] = result["steps"]
    return body


def employee_result(result: dict, run: dict) -> dict:
    methods = result.get("methods")  # absent from runs stored before 12/12/2026
    return {**public(result, run["run_id"]), "mien": run.get("mien", HR_DOMAIN),
            "policy_version": run.get("policy_version", 1),
            "methods": methods and {name: {"hits": row["hits"], "rate": row["rho"], "wilson_95": row["wilson_95"]}
                                    for name, row in methods.items()}}


def named_result(result: dict, run: dict, people: dict[str, list[dict]]) -> dict:
    """The uploader's immediate response. The names are never stored with the run."""
    return {**employee_result(result, run), "exposed_people": people[result["metrics"]["strongest"]],
            "method_people": people}


def _brief(result: dict | None) -> dict | None:
    """Gate numbers of one stage for the admin lists: aggregates only."""
    if result is None:
        return None
    metrics = result["metrics"]
    keep = ("strongest", "hits", "subjects", "rate", "wilson_95", "violations", "schema_flags", "named_sensitive_facts",
            "retained_ordinary_fraction", "median_relative_error")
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


def account_view(accounts: dict, email: str) -> dict:
    account = accounts.get(email.lower())
    if account is None:
        return {"email": email, "name": email, "dept": "", "role": None}
    return {key: account[key] for key in ("email", "name", "dept", "role")}


def run_summary(gateway: "Gateway", run: dict, accounts: dict | None = None) -> dict:
    exports = run.get("exports") or []
    return {"run_id": run["run_id"], "created_at": run["created_at"], "kind": run["kind"],
            "account": account_view(gateway.accounts if accounts is None else accounts, run["account"]), "status": status_of(run),
            "audit": _brief(run["audit"]), "fix": _brief(run.get("fix")),
            "exports": len(exports), "last_export": exports[-1]["at"] if exports else None,
            "mien": run.get("mien", HR_DOMAIN), "policy_version": run.get("policy_version", 1), "exception": exception_view(run)}


@lru_cache(maxsize=4)
def _employee_names_pattern(seed: int) -> re.Pattern:
    names = sorted(employee_names(seed).values(), key=len, reverse=True)
    return re.compile("|".join(map(re.escape, names)) if names else r"(?!)", re.IGNORECASE)


def exception_view(run: dict) -> dict | None:
    exception = run.get("exception")
    if not exception:
        return None
    view = {key: exception.get(key) for key in ("status", "reason", "requested_at", "account", "decided_at", "decided_by", "note")}
    names = _employee_names_pattern(run["settings"]["seed"])
    for field in ("reason", "note"):
        if view[field]:
            view[field] = names.sub("[đã ẩn họ tên]", normalize("NFC", view[field]))
    return view


def employee_run(gateway: "Gateway", run: dict) -> dict:
    """One row of the employee's own history: verdicts, aggregates, exception and what can be done next.

    Never carries the names of people Gateway guessed right: that list is only in the audit and Fix responses
    (AGENTS.md) and is not stored with the run."""
    exports = run.get("exports") or []
    exception = exception_view(run)
    fixed = run.get("fix")
    version = run.get("policy_version", 1)
    domain = run.get("mien", HR_DOMAIN)
    policy = gateway.policy.domain(domain, run["kind"]) if domain != HR_DOMAIN else None
    current = gateway.policy.version() if domain == HR_DOMAIN else (policy.version if policy else None)
    approved = (exception or {}).get("status") == "approved"
    return {"run_id": run["run_id"], "created_at": run["created_at"], "kind": run["kind"],
            "audit": _brief(run["audit"]), "fix": _brief(fixed), "exception": exception,
            "exports": len(exports), "last_export": exports[-1]["at"] if exports else None,
            "mien": domain, "policy_version": version, "policy_current_version": current,
            "can_fix": fixed is None and version == current,
            "can_export": bool(fixed) and (fixed["passed"] or approved),
            "export_by_exception": bool(fixed) and not fixed["passed"] and approved}


def uploaded_view(run: dict) -> dict:
    """Name and size of the uploaded files that can be opened, by form field."""
    files = run.get("files") or {}
    return {field: {"name": files[name].get("filename") or name, "bytes": files[name]["bytes"]}
            for field, name in FIELDS.items() if "bytes" in files.get(name, {})}


def run_detail(gateway: "Gateway", run: dict) -> dict:
    """Everything the admin run page shows: gate numbers before and after Fix and the nine-method aggregates."""
    def stage(result):
        if result is None:
            return None
        return {**_brief(result), "reasons": result["reasons"], "metrics": result["metrics"],
                "methods": result.get("methods"), "exposed": result["exposed"],
                "steps": [{key: step[key] for key in ("step", "label", "changed", "passed")} | {"metrics": step["metrics"]}
                          for step in result.get("steps", [])] or None,
                "at": result.get("at")}
    return {**run_summary(gateway, run), "settings": Settings.from_record(run["settings"]).__dict__,
            "files": {name: {"bytes": value["bytes"]} for name, value in run["files"].items()},
            "uploaded_files": uploaded_view(run),
            "audit": stage(run["audit"]), "fix": stage(run.get("fix"))}


def same_site(request: Request) -> None:
    origin = request.headers.get("origin")
    if origin and urlsplit(origin).netloc != request.headers.get("host"):
        raise GatewayError("Yêu cầu phải đến từ chính trang Gateway.", 403)
    if request.headers.get("sec-fetch-site") == "cross-site":
        raise GatewayError("Yêu cầu phải đến từ chính trang Gateway.", 403)


def create_gateway_router(root: Path, *, config: dict | None = None, env: dict | None = None) -> APIRouter:
    gateway = Gateway(root, config, env)

    @asynccontextmanager
    async def lifespan(_):
        await run_in_threadpool(gateway.resume_drafts)
        yield

    router = APIRouter(prefix="/api/gateway", route_class=GatewayRoute, lifespan=lifespan)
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

    async def uploaded(request: Request, expected_kind: str = "nhay_cam") -> tuple[str, dict[str, bytes], str | None, dict[str, str]]:
        length = request.headers.get("content-length")
        if length is None or not length.isdigit():
            raise GatewayError("Thiếu độ dài yêu cầu (Content-Length).", 411)
        if int(length) > limits["request_bytes"]:
            raise GatewayError(f"Tổng dung lượng tải lên vượt {limits['request_bytes'] // 1_000_000} MB.", 413)
        try:
            form = await request.form(max_files=len(FIELDS) + 1, max_fields=len(FIELDS) + 2)
        except Exception as error:  # malformed multipart or too many parts
            raise GatewayError("Không đọc được dữ liệu tải lên (multipart).", 400) from error
        try:
            kind = form.get("kind")
            if kind not in KINDS:
                raise GatewayError("Chọn loại dữ liệu: nhay_cam hoặc che_het.", 422)
            if kind != expected_kind:
                raise GatewayError("Dữ liệu che hết dùng Fix trực tiếp. Chỉ bản che nhạy cảm mới kiểm định.", 422)
            if form.get(POLICY_FIELD) is not None:
                raise GatewayError("Không tải quan_he.csv: Gateway dùng chính sách quan hệ hiện hành do Admin quản lý.", 422)
            description = form.get("description")
            if description is not None and (not isinstance(description, str) or len(description) > DESCRIPTION_LIMIT):
                raise GatewayError("Mô tả tối đa 2.000 ký tự.", 422)
            files = {}
            filenames = {}
            fields = FIELDS if expected_kind == "nhay_cam" else {
                "ban_nhap": "ban_nhap.tsv", "kg_cong_khai": "kg_cong_khai.tsv", "anh_xa": "anh_xa.tsv"}
            for field, name in fields.items():
                item = form.get(field)
                if item is None and expected_kind == "che_het" and field != "ban_nhap":
                    continue
                if not isinstance(item, UploadFile):
                    raise GatewayError(f"Thiếu file {name}.", 422)
                content = await item.read(limits["file_bytes"] + 1)
                if len(content) > limits["file_bytes"]:
                    raise GatewayError(f"File {name} vượt {limits['file_bytes'] // 1_000_000} MB.", 413)
                if not content:
                    raise GatewayError(f"File {name} trống.", 422)
                files[name] = content
                basename = re.split(r"[/\\]", item.filename or "")[-1]
                shown_name = "".join(char for char in basename if char.isprintable()).strip()
                filenames[name] = shown_name[:255] or name
        finally:
            await form.close()
        return kind, files, description, filenames

    def uploaded_record(account, kind, files, filenames):
        run_id = secrets.token_hex(16)
        folder = gateway.runs / run_id
        (folder / "input").mkdir(parents=True)
        for name, content in files.items():
            (folder / "input" / name).write_bytes(content)
        metadata = {name: {"bytes": len(content), "sha256": hashlib.sha256(content).hexdigest()}
                    for name, content in files.items()}
        for name, filename in filenames.items():
            metadata[name]["filename"] = filename
        return folder, {
            "run_id": run_id, "account": account["email"], "created_at": _now().isoformat(timespec="seconds"),
            "kind": kind, "files": metadata,
            "audit": None, "fix": None, "exports": [],
        }

    def audit_record(run, result, policy_bytes, version, settings):
        digest = hashlib.sha256(policy_bytes).hexdigest()
        run.update(audit=result, settings=settings.__dict__, mien=settings.mien, policy_version=version, policy_sha256=digest)
        run["files"]["quan_he.csv"] = {"bytes": len(policy_bytes), "sha256": digest}

    def queue_request(account, kind, files, description, inspection, choices, filenames):
        folder, run = uploaded_record(account, kind, files, filenames)
        pending = new_request(description, inspection, choices, gateway.policy)
        run["policy_request"] = pending
        # The employee does not wait for the LLM; until it answers, the stored table is the all-sensitive fallback.
        with gateway.policy_review_lock:
            token = gateway.begin_draft(run, account) if pending["choice"] else None
            gateway.save_run(folder, run, account, "policy_request", choice=pending["choice"], overlaps=pending["overlaps"])
            if token:
                gateway.launch_draft(run["run_id"], token)
        return request_view(run)

    @router.post("/fix-full-mask")
    async def full_mask_fix(request: Request):
        try:
            same_site(request)
            account = await run_in_threadpool(gateway.session, request)
            _, files, _, _ = await uploaded(request, "che_het")
            policy = gateway.approved()
            content, changed, removed = await run_in_threadpool(
                fix_full_mask, files["ban_nhap.tsv"], policy, gateway.config["seed"],
                public_kg=files.get("kg_cong_khai.tsv"), mapping_file=files.get("anh_xa.tsv"))
            gateway.log(account["email"], account["role"], "full_mask_fix", changed=changed, removed=removed)
        except NameInValue as error:
            return failure(GatewayError(str(error), 422, error="names"))
        except ValueError as error:
            return failure(GatewayError(str(error), 422, error="format"))
        except GatewayError as error:
            return failure(error)
        headers = {**NO_STORE, "Content-Disposition": f'attachment; filename="{EXPORT_NAME}"', "X-Fix-Changed": str(changed)}
        if removed is not None:
            headers["X-Fix-Removed"] = str(removed)
        return Response(content, media_type="text/tab-separated-values", headers=headers)

    @router.post("/audit")
    async def run_audit(request: Request):
        try:
            same_site(request)
            account = await run_in_threadpool(gateway.session, request)
            kind, files, description, filenames = await uploaded(request)
            settings = gateway.settings()
            try:
                if description is None:
                    policy = gateway.policy.domain(HR_DOMAIN, kind)
                    if policy is None:
                        raise GatewayError("Chưa có chính sách quan hệ đã duyệt. Liên hệ Admin.", 503)
                    approved, version = policy.content, policy.version
                else:
                    inspection = await run_in_threadpool(inspect_schema, files)
                    choices = gateway.policy.matching(kind, inspection.names)
                    if not choices or any(policy.signature != choices[0].signature for policy in choices[1:]):
                        description = inspection.description(description)
                        pending = await run_in_threadpool(queue_request, account, kind, files, description, inspection, choices, filenames)
                        return JSONResponse({"status": pending["status"], "request": pending}, status_code=202, headers=NO_STORE)
                    policy = choices[0]
                    approved, version = policy.content, policy.version
                    if policy.name != HR_DOMAIN:
                        rows = policy.rows
                        inspection.check_rows({key: rows[key] for key in inspection.names}, check_inverses=False)
                        settings = replace(settings, mien=policy.name, person_type=policy.person_type)
                files["quan_he.csv"] = approved
                inputs = await run_in_threadpool(read_upload, files, kind, approved, settings)
                result = await run_in_threadpool(audit, inputs, settings)
            except PolicyMismatch as error:
                gateway.log(account["email"], account["role"], "audit_rejected", kind=kind, error="policy")
                raise GatewayError(str(error), 422, error="policy", differences=error.differences) from error
            except NameInValue as error:
                gateway.log(account["email"], account["role"], "audit_rejected", kind=kind, error="names")
                raise GatewayError(str(error), 422, error="names") from error
            except ValueError as error:
                gateway.log(account["email"], account["role"], "audit_rejected", kind=kind, error="format")
                message = str(error).replace(
                    "không có trong quan_he.csv",
                    "không có trong chính sách quan hệ hiện hành")
                raise GatewayError(message, 422, error="format") from error
            people = await run_in_threadpool(people_by_method, inputs, settings, result, inputs.release)
        except GatewayError as error:
            return failure(error)
        folder, run = await run_in_threadpool(uploaded_record, account, kind, files, filenames)
        audit_record(run, result, approved, version, settings)
        await run_in_threadpool(gateway.save_run, folder, run, account, "audit",
            result="Đạt" if result["passed"] else "Chưa đạt")
        return JSONResponse(named_result(result, run, people), headers=NO_STORE)

    @router.post("/runs/{run_id}/fix")
    async def run_fix(run_id: str, request: Request):
        try:
            same_site(request)
            account = await run_in_threadpool(gateway.session, request)
            folder, run = await run_in_threadpool(gateway.run_folder, run_id, account)
            if not run.get("audit"):
                raise GatewayError("Yêu cầu này chưa có kết quả kiểm định.", 409)
            policy = gateway.policy.domain(run.get("mien", HR_DOMAIN), run["kind"])
            if policy is None:
                raise GatewayError("Không còn chính sách đã duyệt cho lần kiểm định này.", 409)
            version = policy.version
            if run.get("policy_version") is not None and run["policy_version"] != version:
                raise GatewayError(f"Chính sách đã đổi từ phiên bản {run['policy_version']} sang {version} từ lúc kiểm định, "
                                   "hãy kiểm định lại.", 409)
            settings = replace(gateway.settings(), mien=policy.name, person_type=policy.person_type)
            files = gateway.inputs(folder)
            try:
                inputs = await run_in_threadpool(read_upload, files, run["kind"], policy.content, settings)
            except NameInValue as error:
                raise GatewayError(str(error), 409) from error
            except ValueError as error:
                raise GatewayError(f"Chính sách đã đổi từ lúc kiểm định, hãy kiểm định lại. {error}", 409) from error
            result, fixed = await run_in_threadpool(fix, inputs, settings)
            people = await run_in_threadpool(people_by_method, inputs, settings, result, fixed)
        except GatewayError as error:
            return failure(error)
        run["fix"] = {**result, "at": _now().isoformat(timespec="seconds"), "settings": settings.__dict__,
                      "policy_version": version}
        await run_in_threadpool(gateway.save_fixed_file, folder, run, fixed_draft(fixed))
        await run_in_threadpool(gateway.save_run, folder, run, account, "fix",
                                result="Đạt" if result["passed"] else "Chưa đạt",
                                steps=[step["step"] for step in result["steps"]])
        with gateway._people_lock:
            gateway._people.pop((run_id, "fix"), None)
        return JSONResponse(named_result(result, run, people), headers=NO_STORE)

    def require_exception_safe(folder, run, output=None):
        try:
            reason = exception_block(gateway.inputs(folder), run["kind"], Settings.from_record(run["settings"]), output=output)
        except (ValueError, OSError, KeyError) as error:
            raise GatewayError("Không kiểm tra được bản dữ liệu theo chính sách đã lưu. Cần kiểm định lại.", 409) from error
        if reason:
            raise GatewayError(reason, 409)

    @router.get("/runs/{run_id}/export")
    def run_export(run_id: str, request: Request):
        try:
            account = gateway.session(request)
            folder, run = gateway.run_folder(run_id, account)
            exception = run.get("exception") or {}
            by_exception = bool(run.get("fix")) and not run["fix"]["passed"] and exception.get("status") == "approved"
            if not run.get("fix") or not (run["fix"]["passed"] or by_exception):
                raise GatewayError("Chỉ xuất được khi kết quả sau Fix là Đạt, hoặc khi ngoại lệ đã được duyệt.", 409)
            content = gateway.exported_file(folder, run)
            if by_exception:
                require_exception_safe(folder, run, content)
        except GatewayError as error:
            return failure(error)
        name = EXPORT_NAME
        if by_exception:
            name = EXCEPTION_NAME
            header = (f"# XUẤT THEO NGOẠI LỆ: bản này CHƯA ĐẠT cổng phát hành. Lần kiểm định {run_id}, "
                      f"duyệt bởi {exception['decided_by']} lúc {exception['decided_at']}.\n")
            content = header.encode("utf-8") + content
        run["exports"].append({"at": _now().isoformat(timespec="seconds"), "account": account["email"],
                               "sha256": hashlib.sha256(content).hexdigest(), "exception": by_exception})
        gateway.save_run(folder, run, account, "export", file=name, exception=by_exception)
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
            require_exception_safe(folder, run)
        except GatewayError as error:
            return failure(error)
        if run.get("exception"):
            run.setdefault("exception_history", []).append(run["exception"])
        run["exception"] = {"status": "pending", "reason": payload.reason.strip(), "account": account["email"],
                            "requested_at": _now().isoformat(timespec="seconds"), "decided_at": None,
                            "decided_by": None, "note": None}
        gateway.save_run(folder, run, account, "exception_request")
        return JSONResponse(exception_view(run), headers=NO_STORE)

    @router.get("/runs/{run_id}/exception")
    def exception_status(run_id: str, request: Request):
        try:
            account = gateway.session(request)
            _, run = gateway.run_folder(run_id, account)
        except GatewayError as error:
            return failure(error)
        return JSONResponse(exception_view(run) or {"status": None}, headers=NO_STORE)

    # The employee's own history: survives sign-out, so an exception decided later can still be downloaded ----------

    @router.get("/runs")
    def my_runs(request: Request):
        try:
            account = gateway.session(request)
        except GatewayError as error:
            return failure(error)
        mine, total = gateway.history(account["email"])
        policy_requests = gateway.all_runs(account["email"], policy_requests=True)
        policy_requests.sort(key=lambda run: run["policy_request"].get("decided_at") or run["created_at"], reverse=True)
        return JSONResponse({"runs": [employee_run(gateway, run) for run in mine], "total": total,
                             "policy_requests": [request_view(run) for run in policy_requests[:HISTORY_LIMIT]]}, headers=NO_STORE)

    @router.get("/runs/{run_id}")
    def my_run(run_id: str, request: Request):
        try:
            account = gateway.session(request)
            _, run = gateway.run_folder(run_id, account)
        except GatewayError as error:
            return failure(error)
        uploaded_files = uploaded_view(run)
        if not run.get("audit"):
            return JSONResponse({"policy_request": request_view(run), "uploaded_files": uploaded_files}, headers=NO_STORE)
        body = employee_run(gateway, run)
        body["uploaded_files"] = uploaded_files
        body["audit_result"] = employee_result(run["audit"], run)
        body["fix_result"] = employee_result(run["fix"], run) if run.get("fix") else None
        return JSONResponse(body, headers=NO_STORE)

    def uploaded_file(account: dict, folder: Path, run: dict, field: str) -> Response:
        """One uploaded file, unmasked. The caller checks the right to see the run; every view is one log line."""
        name = FIELDS.get(field)
        if name is None or name not in (run.get("files") or {}):
            raise GatewayError("Không tìm thấy file.", 404)
        try:
            content = (folder / "input" / name).read_bytes()
        except FileNotFoundError:
            raise GatewayError("File tải lên không còn trong lần kiểm định này.", 404) from None
        gateway.log(account["email"], account["role"], "view_file", run["run_id"], file=name)
        return Response(content, media_type="text/tab-separated-values; charset=utf-8",
                        headers={**NO_STORE, "X-Content-Type-Options": "nosniff"})

    @router.get("/runs/{run_id}/files/{field}")
    def my_file(run_id: str, field: str, request: Request):
        """For the account that uploaded the file. Admins use the admin route."""
        try:
            account = gateway.session(request)
            return uploaded_file(account, *gateway.run_folder(run_id, account), field)
        except GatewayError as error:
            return failure(error)

    # Current policy (read-only for every signed-in account) --------------------------------------------------------

    @router.get("/policy")
    def current_policy(request: Request):
        try:
            gateway.session(request)
        except GatewayError as error:
            return failure(error)
        body = gateway.policy.read()
        body.pop("editable", None)
        body["known_relations"] = gateway.policy.known_relations()
        return JSONResponse(body, headers=NO_STORE)

    def policy_file(request: Request, kind: str | None = None) -> Response:
        try:
            gateway.session(request)
            if kind is not None and kind not in KINDS:
                raise GatewayError(NOT_FOUND, 404)
            content = gateway.approved()
        except GatewayError as error:
            return failure(error)
        return Response(content, media_type="text/csv; charset=utf-8", headers={
            **NO_STORE, "Content-Disposition": 'attachment; filename="quan_he.csv"'})

    @router.get("/policy/quan_he.csv")
    def policy_csv(request: Request):
        """The one relation table, for both kinds of data."""
        return policy_file(request)

    @router.get("/policy/{kind}/quan_he.csv")
    def policy_csv_of_kind(kind: str, request: Request):
        """Old address, kept for pipelines that still fetch per kind: both kinds now return the same table."""
        return policy_file(request, kind)

    # Admin portal ---------------------------------------------------------------------------------------------------

    def admin(request: Request) -> dict:
        account = gateway.session(request)
        if account["role"] != "admin":
            raise GatewayError(NOT_FOUND, 404)
        return account

    def ok(body) -> JSONResponse:
        return JSONResponse(body, headers=NO_STORE)

    @router.get("/admin/policy-requests")
    def admin_policy_requests(request: Request):
        try:
            admin(request)
        except GatewayError as error:
            return failure(error)
        runs = gateway.all_runs(policy_requests=True)
        accounts = gateway.accounts
        return ok({"pending": sum(run["policy_request"]["status"] in OPEN for run in runs),
                   "drafting": sum(run["policy_request"]["status"] == DRAFTING for run in runs),
                   "requests": [{**request_view(run), "account": run["account"], "choice": run["policy_request"].get("choice"),
                                 "account_name": account_view(accounts, run["account"])["name"]} for run in runs]})

    def admin_request_view(run):
        return {**request_view(run, admin=True, running=gateway.drafting(run["run_id"])),
                "account_name": account_view(gateway.accounts, run["account"])["name"], "uploaded_files": uploaded_view(run)}

    def policy_request_run(run_id):
        folder, run = gateway.admin_run(run_id)
        if "policy_request" not in run:
            raise GatewayError(NOT_FOUND, 404)
        return folder, run

    def schema_of(folder):
        files = {name: (folder / "input" / name).read_bytes() for name in FIELDS.values()}
        return files, inspect_schema(files)

    @router.get("/admin/policy-requests/{run_id}")
    def admin_policy_request(run_id: str, request: Request):
        try:
            admin(request)
            folder, run = policy_request_run(run_id)
            if outdated(run["policy_request"], gateway.policy):  # shown as the next action will see it; saved by that action
                refresh(run["policy_request"], schema_of(folder)[1], gateway.policy)
        except GatewayError as error:
            return failure(error)
        except (OSError, ValueError):
            return failure(GatewayError("Không đọc được hồ sơ yêu cầu kiểm định.", 503))
        return ok(admin_request_view(run))

    def review_policy_request(run_id, request, operation, payload=None):
        try:
            actor = admin(request)
            same_site(request)
            with gateway.policy_review_lock:
                folder, run = policy_request_run(run_id)
                pending = run["policy_request"]
                # A drafting request without a live thread was cut off; only a rerun can take it over.
                if pending["status"] == DRAFTING and operation not in ("draft", "choice"):
                    raise GatewayError("LLM đang soạn nháp cho yêu cầu này. Chờ soạn xong rồi thao tác.", 409)
                if pending["status"] not in (*OPEN, DRAFTING):
                    raise GatewayError("Yêu cầu này đã có quyết định.", 409)
                files, inspection = schema_of(folder)
                refresh(pending, inspection, gateway.policy)
                detail = {}
                token = None
                if operation == "draft":
                    token = gateway.begin_draft(run, actor)
                elif operation == "choice":
                    if pending["status"] == DRAFTING and gateway.drafting(run_id):
                        raise GatewayError("LLM đang soạn nháp cho yêu cầu này. Chờ soạn xong rồi đổi lựa chọn.", 409)
                    if choose(pending, inspection, gateway.policy, payload.kieu, payload.mien):
                        token = gateway.begin_draft(run, actor)
                    detail = {"choice": pending["choice"], "overlaps": pending["overlaps"]}
                elif operation == "edit":
                    changes = edit_request(pending, inspection, payload.relations, gateway.policy)
                    detail = {"changes": [f"{edit['quan_he']} · {edit['cot']}: {edit['old']} → {edit['new']}" for edit in changes]}
                elif operation == "reject":
                    reason = inspection.description(payload.reason)
                    guidance = [flag["message"] for flag in pending["flags"]
                                if flag["message"].startswith("Cần xuất lại với người ở đầu")]
                    pending.update(status=REJECTED, reason=" ".join([reason, *guidance]),
                                   decided_by=actor["email"], decided_at=_now().isoformat(timespec="seconds"))
                else:
                    policy, settings, inputs = approve_request(gateway.policy, pending, inspection, payload.mien, files,
                                                              gateway.settings(), payload.policy_version)
                    if not pending["choices"]:
                        gateway.policy.publish(policy, actor["email"], run_id)
                    with NamedTemporaryFile(dir=folder / "input", delete=False) as output:
                        output.write(policy.content)
                    Path(output.name).replace(folder / "input" / "quan_he.csv")
                    result = audit(inputs, settings)
                    audit_record(run, result, policy.content, policy.version, settings)
                    pending.update(status=AUDITED, decided_by=actor["email"], decided_at=_now().isoformat(timespec="seconds"))
                    detail = {"mien": policy.name, "policy_version": policy.version,
                              "result": "Đạt" if result["passed"] else "Chưa đạt",
                              "choice": pending.get("choice"), "overlaps": pending.get("overlaps"), "added": pending.get("added")}
                gateway.save_run(folder, run, actor, "policy_draft_start" if operation == "draft" else f"policy_{operation}", **detail)
                if token:
                    gateway.launch_draft(run_id, token)
                if operation == "approve" and pending["choices"]:
                    gateway.log(actor["email"], actor["role"], "policy_domain_select", run_id,
                                mien=run["mien"], policy_version=run["policy_version"])
                if operation == "approve" and policy.name == HR_DOMAIN and pending.get("added"):
                    # The HR page lists its history from `policy_change`.
                    gateway.log(actor["email"], actor["role"], "policy_change", run_id, version_from=policy.version - 1,
                                version_to=policy.version,
                                changes=[f"Thêm quan hệ {name} ({policy.rows[name]['loai']})" for name in pending["added"]])
        except GatewayError as error:
            return failure(error)
        except PolicyError as error:
            return failure(GatewayError(str(error), error.status_code))
        except ValueError as error:
            return failure(GatewayError(str(error), 422))
        except OSError:
            return failure(GatewayError("Không đọc hoặc lưu được hồ sơ yêu cầu kiểm định.", 503))
        return ok(admin_request_view(run))

    @router.post("/admin/policy-requests/{run_id}/draft")
    def admin_policy_redraft(run_id: str, request: Request):
        return review_policy_request(run_id, request, "draft")

    @router.post("/admin/policy-requests/{run_id}/choice")
    def admin_policy_request_choice(run_id: str, payload: ChooseDomain, request: Request):
        return review_policy_request(run_id, request, "choice", payload)

    @router.put("/admin/policy-requests/{run_id}/relations")
    def admin_policy_request_edit(run_id: str, payload: ReviewRows, request: Request):
        return review_policy_request(run_id, request, "edit", payload)

    @router.post("/admin/policy-requests/{run_id}/approve")
    def admin_policy_request_approve(run_id: str, payload: ApprovePolicy, request: Request):
        return review_policy_request(run_id, request, "approve", payload)

    @router.post("/admin/policy-requests/{run_id}/reject")
    def admin_policy_request_reject(run_id: str, payload: RejectPolicy, request: Request):
        return review_policy_request(run_id, request, "reject", payload)

    @router.get("/admin/summary")
    def admin_summary(request: Request):
        try:
            admin(request)
            settings = gateway.settings()
        except GatewayError as error:
            return failure(error)
        runs = gateway.all_runs()
        final = [run.get("fix") or run["audit"] for run in runs]
        counts = {
            "runs": len(runs), "passed": sum(result["passed"] for result in final),
            "failed": sum(not result["passed"] for result in final),
            "audit_passed": sum(run["audit"]["passed"] for run in runs),
            "fixed": sum(run.get("fix") is not None for run in runs),
            "exported": sum(bool(run.get("exports")) for run in runs),
            "status": {status: sum(status_of(run) == status for run in runs)
                       for status in STATUSES}}
        accounts = gateway.accounts
        return ok({"runs": len(runs), "accounts": len({run["account"] for run in runs}), "by_kind": {"nhay_cam": counts},
                   "exceptions_pending": sum((run.get("exception") or {}).get("status") == "pending" for run in runs),
                   "recent": [run_summary(gateway, run, accounts) for run in runs[:8]],
                   "settings": {"seed": settings.seed,
                                "two_key": settings.two_key}})

    @router.get("/admin/accounts")
    def admin_accounts(request: Request):
        try:
            admin(request)
        except GatewayError as error:
            return failure(error)
        accounts = gateway.accounts
        return ok({
            "accounts": [
                {**account_view(accounts, email), "active": accounts[email].get("active", True)}
                for email in sorted(accounts)
            ],
            "editable": gateway.store is not None,
        })

    def employee_store() -> GatewayStore:
        if gateway.store is None:
            raise GatewayError("Cần kết nối PostgreSQL để thay đổi tài khoản.", 503)
        return gateway.store

    @router.post("/admin/accounts", status_code=201)
    def admin_create_employee(payload: EmployeeCreate, request: Request):
        try:
            actor = admin(request)
            same_site(request)
            email = payload.email.lower()
            event = gateway.event(actor["email"], actor["role"], "account_create", target=email)
            account = employee_store().create_employee(email, payload.name, payload.dept, payload.password, event)
            if account is None:
                raise GatewayError("Tên đăng nhập đã được sử dụng.", 409)
        except GatewayError as error:
            return failure(error)
        return JSONResponse(account, status_code=201, headers=NO_STORE)

    @router.put("/admin/accounts/{email}")
    def admin_update_employee(email: str, payload: EmployeeUpdate, request: Request):
        try:
            actor = admin(request)
            same_site(request)
            email = email.lower()
            event = gateway.event(actor["email"], actor["role"], "account_update", target=email)
            account = employee_store().update_employee(email, payload.name, payload.dept, payload.active, payload.password, event)
            if account is None:
                raise GatewayError("Không tìm thấy tài khoản nhân viên.", 404)
        except GatewayError as error:
            return failure(error)
        return ok(account)

    @router.get("/admin/runs")
    def admin_runs(request: Request, account: str | None = None):
        try:
            admin(request)
        except GatewayError as error:
            return failure(error)
        accounts = gateway.accounts
        return ok({"runs": [run_summary(gateway, run, accounts)
                            for run in gateway.all_runs(account.lower() if account is not None else None)]})

    @router.get("/admin/runs/{run_id}")
    def admin_run(run_id: str, request: Request):
        try:
            admin(request)
            _, run = gateway.admin_run(run_id)
            if not run.get("audit"):
                raise GatewayError(NOT_FOUND, 404)
        except GatewayError as error:
            return failure(error)
        return ok(run_detail(gateway, run))

    @router.get("/admin/runs/{run_id}/files/{field}")
    def admin_file(run_id: str, field: str, request: Request):
        """Any account's uploaded file, for audited runs and for runs waiting on a policy request."""
        try:
            account = admin(request)
            return uploaded_file(account, *gateway.admin_run(run_id), field)
        except GatewayError as error:
            return failure(error)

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
        entries, total = gateway.log_page(offset, limit)
        names = {email: account["name"] for email, account in gateway.accounts.items()}
        items = [{**entry, "name": (None if entry["action"].startswith("policy_") and entry["action"] != "policy_change"
                                  else names.get(str(entry.get("account", "")).lower()))}
                 for entry in entries]
        return ok({"total": total, "offset": offset, "limit": limit, "items": items})

    @router.get("/admin/policy")
    def admin_policy(request: Request, mien: str = HR_DOMAIN):
        try:
            admin(request)
            domains = gateway.policy.domain_names()
            if mien != HR_DOMAIN:
                policy = gateway.policy.domain(mien, "nhay_cam")
                if policy is None:
                    raise GatewayError(NOT_FOUND, 404)
                return ok({"mien": mien, "domains": domains, "version": policy.version,
                           "allowed_kinds": ["nhay_cam"], "relations": list(policy.rows.values()),
                           "added": gateway.policy.added(mien)})
        except GatewayError as error:
            return failure(error)
        names = {email: account["name"] for email, account in gateway.accounts.items()}
        entries, _ = gateway.log_page(0, 20, "policy_change")
        history = [{**entry, "name": names.get(str(entry.get("account", "")).lower())} for entry in entries]
        return ok({**gateway.policy.read(), "history": history, "mien": mien, "domains": domains, "allowed_kinds": list(KINDS),
                   "added": gateway.policy.added(mien)})

    @router.put("/admin/policy")
    def admin_policy_update(payload: PolicyUpdate, request: Request):
        try:
            same_site(request)
            account = admin(request)
            before = gateway.policy.version()
            policy, changes = gateway.policy.update(payload.version, payload.relations, account["email"])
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
        accounts = gateway.accounts
        runs = [run_summary(gateway, run, accounts) for run in gateway.all_runs() if run.get("exception")]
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
            if payload.decision == "approve":
                require_exception_safe(folder, run, gateway.exported_file(folder, run))
        except GatewayError as error:
            return failure(error)
        approved = payload.decision == "approve"
        run["exception"].update({"status": "approved" if approved else "rejected", "note": payload.note.strip(),
                                 "decided_at": _now().isoformat(timespec="seconds"), "decided_by": account["email"]})
        summary = run_summary(gateway, run)
        gateway.save_run(folder, run, account, "exception_approve" if approved else "exception_reject",
                         note=summary["exception"]["note"][:300])
        return ok(summary)

    return router

"""PostgreSQL metadata for Gateway. The TSV store stays on the private filesystem."""

from __future__ import annotations

from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import secrets

from dotenv import dotenv_values
import psycopg
from psycopg.conninfo import conninfo_to_dict
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from .settings import ROOT, Settings


DSN_KEY = "GATEWAY_POSTGRES_DSN"
ADMIN_DSN_KEY = "GATEWAY_POSTGRES_ADMIN_DSN"
RUN_KEY = re.compile(r"[0-9a-f]{32}")
ACCOUNT_COLUMNS = "email, name, dept, role, active"
ACCOUNTS = f"SELECT {ACCOUNT_COLUMNS} FROM gateway.accounts WHERE role IS NOT NULL"
RUNS = ("SELECT r.record, r.revision, e.decision FROM gateway.runs r "
        "LEFT JOIN gateway.exceptions e USING (run_id) WHERE r.archive_key IS NULL")
AUDITED = " AND r.record->>'kind' = 'nhay_cam' AND r.record->>'audit' IS NOT NULL"
POLICY_REQUEST = " AND r.record->>'kind' = 'nhay_cam' AND r.record ? 'policy_request'"


class GatewayStorageError(RuntimeError):
    """An error whose text is safe for the HTTP layer."""


class GatewayConflict(GatewayStorageError):
    """The stored run changed between the read and the write."""


def gateway_dsn(root: Path, env: dict | None = None) -> str:
    if env is not None:
        return env.get(DSN_KEY) or ""
    return os.environ.get(DSN_KEY, dotenv_values(root / ".env.storage").get(DSN_KEY)) or ""


def password_digest(password: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 600_000)


@contextmanager
def connection(dsn: str):
    try:
        with psycopg.connect(dsn, connect_timeout=5, row_factory=dict_row) as conn:
            yield conn
    except psycopg.Error:
        raise GatewayStorageError("Không truy cập được cơ sở dữ liệu Gateway.") from None


def _entry(conn, event: dict, legacy_key: str | None = None) -> None:
    conn.execute(
        "INSERT INTO gateway.audit_events (action, entry, legacy_key) VALUES (%s, %s, %s) "
        "ON CONFLICT (legacy_key) DO NOTHING",
        (event["action"], Jsonb(event), legacy_key),
    )


def _record(run: dict) -> Jsonb:
    return Jsonb({key: value for key, value in run.items() if key not in {"_revision", "exception"}})


def _insert_run(conn, run: dict) -> bool:
    return conn.execute(
        "INSERT INTO gateway.runs (run_id, account, created_at, record) VALUES (%s, %s, %s, %s) "
        "ON CONFLICT (run_id) DO NOTHING RETURNING run_id",
        (run["run_id"], run["account"], run["created_at"], _record(run)),
    ).fetchone() is not None


def _save_exception(conn, run: dict) -> None:
    if run.get("exception"):
        conn.execute(
            "INSERT INTO gateway.exceptions (run_id, decision) VALUES (%s, %s) "
            "ON CONFLICT (run_id) DO UPDATE SET decision = excluded.decision",
            (run["run_id"], Jsonb(run["exception"])),
        )


def _unpack(row: dict) -> dict:
    run = {**row["record"], "_revision": row["revision"]}
    if row["decision"] is not None:
        run["exception"] = row["decision"]
    return run


class GatewayStore:
    def __init__(self, dsn: str):
        self._dsn = dsn

    def accounts(self) -> dict:
        with connection(self._dsn) as conn:
            return {row["email"]: row for row in conn.execute(ACCOUNTS)}

    def account(self, email: str, *, credentials: bool = False) -> dict | None:
        fields = ACCOUNT_COLUMNS + ", session_version"
        if credentials:
            fields += ", password_salt, password_hash"
        with connection(self._dsn) as conn:
            return conn.execute(
                f"SELECT {fields} FROM gateway.accounts WHERE role IS NOT NULL AND active AND email = %s",
                (email,),
            ).fetchone()

    def create_employee(self, email: str, name: str, dept: str, password: str, event: dict) -> dict | None:
        salt = secrets.token_bytes(16)
        digest = password_digest(password, salt)
        with connection(self._dsn) as conn:
            account = conn.execute(
                "INSERT INTO gateway.accounts (email, name, dept, role, password_salt, password_hash) "
                "VALUES (%s, %s, %s, 'user', %s, %s) ON CONFLICT (email) DO NOTHING "
                f"RETURNING {ACCOUNT_COLUMNS}",
                (email, name, dept, salt, digest),
            ).fetchone()
            if account:
                _entry(conn, event)
            return account

    def update_employee(self, email: str, name: str, dept: str, active: bool, password: str | None, event: dict) -> dict | None:
        salt = secrets.token_bytes(16) if password is not None else None
        digest = password_digest(password, salt) if password is not None else None
        with connection(self._dsn) as conn:
            account = conn.execute(
                "UPDATE gateway.accounts SET name = %s, dept = %s, active = %s, "
                "password_salt = COALESCE(%s, password_salt), password_hash = COALESCE(%s, password_hash), "
                "session_version = session_version + CASE WHEN active <> %s OR %s THEN 1 ELSE 0 END "
                "WHERE email = %s AND role = 'user' "
                f"RETURNING {ACCOUNT_COLUMNS}",
                (name, dept, active, salt, digest, active, password is not None, email),
            ).fetchone()
            if account:
                _entry(conn, event)
            return account

    def run(self, run_id: str) -> dict | None:
        with connection(self._dsn) as conn:
            row = conn.execute(RUNS + " AND r.run_id = %s", (run_id,)).fetchone()
            return _unpack(row) if row else None

    def runs(self, account: str | None = None, *, policy_requests: bool = False) -> list[dict]:
        match = " AND r.account = %s" if account is not None else ""
        params = (account,) if account is not None else ()
        scope = POLICY_REQUEST if policy_requests else AUDITED
        with connection(self._dsn) as conn:
            return [_unpack(row) for row in conn.execute(RUNS + scope + match + " ORDER BY r.created_at DESC, r.run_id DESC", params)]

    def history(self, email: str, limit: int) -> tuple[list[dict], int]:
        with connection(self._dsn) as conn:
            conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            rows = conn.execute(RUNS + AUDITED + " AND r.account = %s ORDER BY r.created_at DESC, r.run_id DESC LIMIT %s",
                                (email, limit))
            total = conn.execute(
                "SELECT count(*) AS total FROM gateway.runs r WHERE account = %s AND archive_key IS NULL" + AUDITED,
                (email,),
            ).fetchone()["total"]
            return [_unpack(row) for row in rows], total

    def save_run(self, run: dict, event: dict) -> None:
        with connection(self._dsn) as conn:
            if "_revision" in run:
                changed = conn.execute(
                    "UPDATE gateway.runs SET record = %s, revision = revision + 1 "
                    "WHERE run_id = %s AND revision = %s AND archive_key IS NULL RETURNING run_id",
                    (_record(run), run["run_id"], run["_revision"]),
                ).fetchone() is not None
            else:
                changed = _insert_run(conn, run)
            if not changed:
                raise GatewayConflict("Lần kiểm định vừa thay đổi. Hãy tải lại kết quả rồi thử lại.")
            _save_exception(conn, run)
            _entry(conn, event)

    def log(self, event: dict) -> None:
        with connection(self._dsn) as conn:
            _entry(conn, event)

    def log_page(self, offset: int, limit: int, action: str | None = None) -> tuple[list[dict], int]:
        where = " WHERE archive_key IS NULL"
        args = ()
        if action is not None:
            where += " AND action = %s"
            args = (action,)
        with connection(self._dsn) as conn:
            conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            rows = conn.execute("SELECT entry FROM gateway.audit_events" + where + " ORDER BY event_id DESC LIMIT %s OFFSET %s",
                                (*args, limit, offset))
            total = conn.execute("SELECT count(*) AS total FROM gateway.audit_events" + where, args).fetchone()["total"]
            return [row["entry"] for row in rows], total


def _gateway_admin_dsn(root: Path, dsn: str) -> str:
    storage_env = root / ".env.storage"
    gateway_admin = os.environ.get(ADMIN_DSN_KEY, dotenv_values(storage_env).get(ADMIN_DSN_KEY))
    admin_dsn = gateway_admin or Settings.from_env(storage_env).postgres_admin_dsn
    if not admin_dsn:
        raise GatewayStorageError("Cần cấu hình tài khoản quản trị cơ sở dữ liệu Gateway.")
    role = conninfo_to_dict(dsn)
    admin = conninfo_to_dict(admin_dsn)
    if role.get("user") in (None, admin.get("user")) or any(
        role.get(field) != admin.get(field) for field in ("host", "hostaddr", "port", "dbname")
    ):
        raise GatewayStorageError("Gateway cần tài khoản chạy riêng trên cùng cơ sở dữ liệu PostgreSQL.")
    return admin_dsn


def import_gateway(root: Path = ROOT) -> dict:
    """Import legacy files into an existing Gateway database."""
    dsn = gateway_dsn(root)
    if not dsn:
        raise GatewayStorageError("Cần cấu hình GATEWAY_POSTGRES_DSN trước khi nhập dữ liệu Gateway.")
    admin_dsn = _gateway_admin_dsn(root, dsn)
    config = json.loads((root / "audit_demo/gateway_config.json").read_bytes())
    secrets_env = {**dotenv_values(root / ".env", interpolate=False), **os.environ}
    private = root / "data" / "private"
    with connection(admin_dsn) as conn:
        conn.execute("SELECT pg_advisory_xact_lock(hashtext('gateway.migration'))")
        if not conn.execute("SELECT to_regclass('gateway.accounts') IS NOT NULL AS ready").fetchone()["ready"]:
            raise GatewayStorageError("Hãy chạy audit_storage/sql/setup_gateway.sql bằng psql trước khi nhập dữ liệu.")
        with connection(dsn) as runtime:
            privileged = runtime.execute(
                "SELECT rolsuper OR rolcreaterole OR rolcreatedb OR rolreplication OR rolbypassrls AS privileged "
                "FROM pg_roles WHERE rolname = current_user"
            ).fetchone()["privileged"]
            if privileged:
                raise GatewayStorageError("Tài khoản PostgreSQL chạy Gateway có quyền quản trị.")
            runtime.execute("SELECT 1 FROM gateway.accounts LIMIT 1")
        for user in config["accounts"]:
            email = user["email"].lower()
            existing = conn.execute("SELECT role FROM gateway.accounts WHERE email = %s", (email,)).fetchone()
            if existing and existing["role"] is not None:
                continue
            password = secrets_env.get(user["password_env"])
            if not password:
                raise GatewayStorageError("Thiếu mật khẩu tài khoản cấu hình để nhập Gateway.")
            salt = secrets.token_bytes(16)
            conn.execute(
                "INSERT INTO gateway.accounts (email, name, dept, role, password_salt, password_hash) "
                "VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT (email) DO UPDATE SET "
                "name = excluded.name, dept = excluded.dept, role = excluded.role, "
                "password_salt = excluded.password_salt, password_hash = excluded.password_hash "
                "WHERE gateway.accounts.role IS NULL",
                (email, user["name"], user["dept"], user["role"], salt, password_digest(password, salt)),
            )
        for record in sorted((private / "gateway_runs").glob("*/run.json")):
            if not RUN_KEY.fullmatch(record.parent.name):
                continue
            run = json.loads(record.read_bytes())
            if run["run_id"] != record.parent.name:
                raise GatewayStorageError("Mã lần kiểm định không khớp thư mục lưu trữ.")
            conn.execute("INSERT INTO gateway.accounts (email, name, dept) VALUES (%s, %s, '') ON CONFLICT DO NOTHING",
                         (run["account"], run["account"]))
            if _insert_run(conn, run):
                _save_exception(conn, run)
        log = private / "gateway_log.jsonl"
        if log.is_file():
            for number, line in enumerate(log.read_bytes().splitlines(), 1):
                if line.strip():
                    _entry(conn, json.loads(line), f"{number}:{hashlib.sha256(line).hexdigest()}")
        counts = conn.execute(
            "SELECT (SELECT count(*) FROM gateway.accounts WHERE role IS NOT NULL) AS accounts,"
            " (SELECT count(*) FROM gateway.runs WHERE archive_key IS NULL) AS runs,"
            " (SELECT count(*) FROM gateway.exceptions e JOIN gateway.runs r USING (run_id) WHERE r.archive_key IS NULL) AS exceptions,"
            " (SELECT count(*) FROM gateway.audit_events WHERE archive_key IS NULL) AS events"
        ).fetchone()
    return counts


def archive_gateway(root: Path, archive_key: str) -> dict:
    """Keep DB history under the same archive key as its private files."""
    dsn = gateway_dsn(root)
    if not dsn:
        return {}
    with connection(_gateway_admin_dsn(root, dsn)) as conn:
        runs = conn.execute("UPDATE gateway.runs SET archive_key = %s WHERE archive_key IS NULL", (archive_key,)).rowcount
        events = conn.execute("UPDATE gateway.audit_events SET archive_key = %s WHERE archive_key IS NULL", (archive_key,)).rowcount
    return {"runs": runs, "events": events}

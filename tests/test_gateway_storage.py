"""Opt-in PostgreSQL integration using a fresh database and runtime role."""

import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo

from audit_demo.gateway import CONFIG
from audit_storage.gateway import ADMIN_DSN_KEY, DSN_KEY, GatewayConflict, GatewayStore, import_gateway
from audit_storage.local import PG_BIN
from audit_storage.settings import ROOT, Settings
from risk_engine import export_gateway, gateway_audit
from tests.test_gateway_admin import ADMIN
from tests.test_gateway_api import ENV, NEEDS_DATA, NV2, SEED, app_for, signed_in, upload


@unittest.skipUnless(os.getenv("GATEWAY_STORAGE_INTEGRATION") == "1", "Cần PostgreSQL cục bộ")
@NEEDS_DATA
class GatewayPostgres(unittest.TestCase):
    def test_import_open_approve_and_save_new_fix(self):
        admin_dsn = Settings.from_env().postgres_admin_dsn
        token = secrets.token_hex(8)
        database, role = f"gateway_test_{token}", f"gateway_role_{token}"
        password = secrets.token_urlsafe(24)
        runtime = make_conninfo(admin_dsn, dbname=database, user=role, password=password)
        admin = conninfo_to_dict(admin_dsn)
        env = {
            **os.environ,
            "PGHOST": admin["host"],
            "PGPORT": admin["port"],
            "PGUSER": admin["user"],
            "PGPASSWORD": admin["password"],
            "PGDATABASE": "postgres",
            "GATEWAY_ROLE_PASSWORD": password,
        }
        command = [
            shutil.which("psql") or str(PG_BIN / "psql.exe"),
            "-X", "-w", "-v", f"gateway_database={database}", "-v", f"gateway_role={role}",
            "-f", str(ROOT / "audit_storage/sql/setup_gateway.sql"),
        ]
        with psycopg.connect(admin_dsn, autocommit=True, connect_timeout=5) as conn, TemporaryDirectory() as temporary:
            try:
                for setup_env in (env, {**env, "GATEWAY_ROLE_PASSWORD": ""}):
                    setup = subprocess.run(command, env=setup_env, capture_output=True, timeout=30)
                    self.assertEqual(setup.returncode, 0, "Gateway setup SQL did not complete")
                self.check_gateway(Path(temporary), make_conninfo(admin_dsn, dbname=database), runtime)
            finally:
                conn.execute(sql.SQL("DROP DATABASE IF EXISTS {}").format(sql.Identifier(database)))
                conn.execute(sql.SQL("DROP ROLE IF EXISTS {}").format(sql.Identifier(role)))

    def check_gateway(self, root: Path, admin_dsn: str, runtime: str):
        (root / "audit_demo").mkdir()
        shutil.copyfile(CONFIG, root / "audit_demo/gateway_config.json")
        private = root / "data/private"
        gateway_audit.init_policy(SEED, out=private / "gateway_policy")
        legacy = app_for(root)
        employee = signed_in(legacy)
        admin = signed_in(app_for(root), ADMIN)
        self.assertEqual(admin.put("/api/gateway/admin/policy", json={"version": 1, "threshold": .05}).status_code, 200)
        full = export_gateway.bundle(SEED, "che_het")
        audited = upload(employee, "che_het", full).json()
        path = f"/api/gateway/runs/{audited['run_id']}"
        self.assertEqual(employee.post(f"{path}/fix").json()["result"], "Chưa đạt")
        self.assertEqual(employee.post(f"{path}/exception", json={"reason": "Cần gửi bản thử cho kiểm toán."}).json()["status"], "pending")
        saved_run = private / "gateway_runs" / audited["run_id"] / "run.json"
        legacy_bytes = saved_run.read_bytes()
        legacy_log = private / "gateway_log.jsonl"
        old_log = legacy_log.read_bytes()

        env = {**ENV, ADMIN_DSN_KEY: admin_dsn, DSN_KEY: runtime}
        (root / ".env.storage").write_text(f"{DSN_KEY}='{runtime}'\n", encoding="utf-8")
        with patch.dict(os.environ, env):
            counts = import_gateway(root)
            self.assertEqual((counts["accounts"], counts["runs"], counts["exceptions"]), (3, 1, 1))
            self.assertEqual(import_gateway(root), counts)
            self.assertEqual(saved_run.read_bytes(), legacy_bytes)
            self.assertEqual(legacy_log.read_bytes(), old_log)

            store = GatewayStore(runtime)
            credentials = store.account("nv1", credentials=True)
            self.assertEqual(len(credentials["password_salt"]), 16)
            self.assertEqual(len(credentials["password_hash"]), 32)
            employee = signed_in(app_for(root, env=env))
            other = signed_in(app_for(root, env=env), NV2)
            self.assertEqual(employee.get("/api/gateway/runs").json()["total"], 1)
            self.assertEqual(employee.get(path).json()["run_id"], audited["run_id"])
            self.assertEqual(other.get(path).status_code, 404)
            self.assertEqual(employee.get(f"{path}/export").status_code, 409)

            old = store.run(audited["run_id"])
            admin = signed_in(app_for(root, env=env), ADMIN)
            decision = admin.post(f"/api/gateway/admin/exceptions/{audited['run_id']}", json={"decision": "approve"})
            self.assertEqual(decision.status_code, 200)
            with self.assertRaises(GatewayConflict):
                store.save_run(old, {"action": "stale_write"})
            self.assertEqual(store.log_page(0, 5, "exception_approve")[1], 1)
            self.assertEqual(store.log_page(0, 5, "stale_write")[1], 0)
            self.assertEqual(employee.get(f"{path}/export").status_code, 200)

            draft = export_gateway.bundle(SEED, "nhay_cam", version="v3_3")
            new_audit = upload(employee, "nhay_cam", draft).json()
            new_id = new_audit["run_id"]
            new_path = f"/api/gateway/runs/{new_id}"
            self.assertEqual(employee.post(f"{new_path}/fix").json()["result"], "Đạt")
            stored = store.run(new_id)
            self.assertNotIn("exposed_people", stored["audit"])
            folder = private / "gateway_runs" / new_id
            self.assertFalse((folder / "run.json").exists())
            self.assertIn("file_sha256", stored["fix"])
            self.assertEqual(employee.get(f"{new_path}/export").content,
                             (folder / f"fixed-{stored['fix']['file_sha256']}.tsv").read_bytes())
            self.assertEqual(json.loads(saved_run.read_bytes())["exception"]["status"], "pending")

            self.check_employee_management(root, env, admin, employee, {audited["run_id"], new_id})
            self.check_policy_requests(root, env, admin, employee)

            gateway_audit.reset_demo(root)
            self.assertEqual(employee.get("/api/gateway/runs").json()["total"], 0)
            self.assertEqual(employee.get(path).status_code, 404)

    def check_policy_requests(self, root, env, admin, employee):
        from risk_engine.policy_draft import draft_policy
        from tests.test_gateway_lp import POLICY, POLICY_REQUEST, join_drafts, mock_client, submit

        client = mock_client("not JSON")
        with patch("audit_demo.gateway_requests.draft_policy",
                   side_effect=lambda *args, **kwargs: draft_policy(*args, **kwargs, allow_mock=True,
                                                                   client_factory=lambda: client)):
            response = submit(employee)
            join_drafts()
        self.assertEqual(response.status_code, 202, response.text)
        identifier = response.json()["request"]["run_id"]
        history = signed_in(app_for(root, env=env)).get("/api/gateway/runs").json()
        self.assertEqual(history["total"], 2)
        self.assertEqual(history["policy_requests"][0]["run_id"], identifier)
        endpoint = f"{POLICY_REQUEST}/{identifier}"
        rows = [{key: value for key, value in row.items() if key != "nguoi_ngoai_biet"} for row in POLICY]
        self.assertEqual(admin.put(f"{endpoint}/relations", json={"relations": rows}).status_code, 200)
        response = admin.post(f"{endpoint}/approve", json={"mien": "mien_postgres"})
        self.assertEqual(response.status_code, 200, response.text)
        history = employee.get("/api/gateway/runs").json()
        self.assertEqual(history["total"], 3)
        self.assertEqual(history["policy_requests"][0]["status"], "da_kiem_dinh")
        self.assertEqual(employee.get(f"/api/gateway/runs/{identifier}").json()["mien"], "mien_postgres")

    def check_employee_management(self, root, env, admin, employee, run_ids):
        accounts = "/api/gateway/admin/accounts"
        login = "/api/gateway/login"
        profile = {"email": "New.Employee", "name": "Nhân viên mới", "dept": "CNTT", "password": "initial-test-password"}
        self.assertEqual(employee.post(accounts, json=profile).status_code, 404)
        self.assertEqual(admin.post(accounts, json=profile, headers={"Origin": "https://other.invalid"}).status_code, 403)
        self.assertEqual(admin.post(accounts, json={**profile, "role": "admin"}).status_code, 422)
        created = admin.post(accounts, json=profile)
        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.json(), {"email": "new.employee", "name": profile["name"], "dept": "CNTT",
                                          "role": "user", "active": True})
        self.assertEqual(admin.post(accounts, json=profile).status_code, 409)
        listing = admin.get(accounts).json()
        self.assertTrue(listing["editable"])
        self.assertIn(created.json(), listing["accounts"])
        runs = "/api/gateway/admin/runs"
        self.assertEqual({row["run_id"] for row in admin.get(runs, params={"account": "nv1"}).json()["runs"]}, run_ids)
        self.assertEqual(admin.get(runs, params={"account": "new.employee"}).json()["runs"], [])

        opened = signed_in(app_for(root, env=env), ("new.employee", profile["password"]))
        path = f"{accounts}/new.employee"
        edit = {"name": "Tên mới", "dept": "Kế toán", "active": True, "password": "replacement-test-password"}
        self.assertEqual(admin.put(f"{accounts}/admin", json=edit).status_code, 404)
        self.assertEqual(employee.put(path, json=edit).status_code, 404)
        self.assertEqual(admin.put(path, json=edit).json()["name"], "Tên mới")
        self.assertEqual(opened.get("/api/gateway/me").status_code, 401)
        self.assertEqual(opened.post(login, json={"email": "new.employee", "password": profile["password"]}).status_code, 401)
        opened = signed_in(opened, ("new.employee", edit["password"]))
        edit.pop("password")
        self.assertFalse(admin.put(path, json={**edit, "active": False}).json()["active"])
        self.assertEqual(opened.get("/api/gateway/me").status_code, 401)
        self.assertTrue(admin.put(path, json=edit).json()["active"])
        self.assertEqual(opened.get("/api/gateway/me").status_code, 401)
        signed_in(opened, ("new.employee", "replacement-test-password"))
        logs = admin.get("/api/gateway/admin/log").text
        self.assertIn("account_create", logs)
        self.assertNotIn("replacement-test-password", logs)

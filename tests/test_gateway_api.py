"""Gateway employee portal API: sign-in, audit of the demo sets, policy check, Fix, export and what never leaks."""
import json
from pathlib import Path
import re
import shutil
import tempfile
import unittest

from fastapi import FastAPI
from fastapi.testclient import TestClient

from audit_demo.gateway import COOKIE, CONFIG, create_gateway_router
from company_rag.two_key_dataset import destination_for
from company_rag.v3_dataset import DEFAULT_OUTPUT as V3_1_OUTPUT
from risk_engine import export_gateway, gateway_audit

SEED = 4242
HAS_DATA = all((folder / "manifest.json").is_file() for folder in (
    V3_1_OUTPUT / str(SEED), destination_for(SEED, "standard"), destination_for(SEED, "inverse")))
NEEDS_DATA = unittest.skipUnless(HAS_DATA, "Cần bộ dữ liệu Minh Hòa v3.1, v3.2 và v3.3 seed 4242 trên máy")
ENV = {"GATEWAY_SESSION_KEY": "k" * 40, "GATEWAY_PASSWORD_LAN": "mat-khau-lan", "GATEWAY_PASSWORD_QUAN": "mat-khau-quan",
       "GATEWAY_PASSWORD_HOA": "mat-khau-hoa"}
LAN = ("lan.tran@minhhoa.test", "mat-khau-lan")
QUAN = ("quan.le@minhhoa.test", "mat-khau-quan")
LEAKS = re.compile(r"NV\d{4}|PUB_|SRC_|ANO_\d{5}\tNV")


def app_for(root: Path, *, env=ENV, **config_changes) -> TestClient:
    config = json.loads(CONFIG.read_bytes())
    for key, value in config_changes.items():
        config[key] = {**config[key], **value} if isinstance(value, dict) else value
    app = FastAPI()
    app.include_router(create_gateway_router(root, config=config, env=env))
    return TestClient(app)


def signed_in(client: TestClient, who=LAN) -> TestClient:
    response = client.post("/api/gateway/login", json={"email": who[0], "password": who[1]})
    assert response.status_code == 200, response.text
    return client


def upload(client: TestClient, kind: str, files: dict[str, bytes]):
    parts = {field: (name, files[name], "text/plain") for field, name in
             (("ban_nhap", "ban_nhap.tsv"), ("kg_goc", "kg_goc.tsv"), ("anh_xa", "anh_xa.tsv"), ("quan_he", "quan_he.csv"))}
    return client.post("/api/gateway/audit", data={"kind": kind}, files=parts)


class Login(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root)
        self.client = app_for(self.root)

    def test_wrong_password_and_unknown_account_are_refused_the_same_way(self):
        for email, password in (("lan.tran@minhhoa.test", "sai"), ("ai.do@minhhoa.test", "mat-khau-lan")):
            response = self.client.post("/api/gateway/login", json={"email": email, "password": password})
            self.assertEqual(response.status_code, 401)
            self.assertEqual(response.json()["detail"], "Sai email hoặc mật khẩu.")
            self.assertNotIn(COOKIE, response.cookies)

    def test_login_sets_an_httponly_signed_cookie_and_me_returns_the_account(self):
        response = self.client.post("/api/gateway/login", json={"email": "LAN.TRAN@minhhoa.test", "password": "mat-khau-lan"})
        self.assertEqual(response.json()["role"], "user")
        header = response.headers["set-cookie"]
        self.assertIn("HttpOnly", header)
        self.assertIn("SameSite=strict", header)
        self.assertNotIn("mat-khau", header)
        me = self.client.get("/api/gateway/me").json()
        self.assertEqual((me["email"], me["name"], me["role"]), ("lan.tran@minhhoa.test", "Lan Trần", "user"))

    def test_admin_role_comes_from_server_config(self):
        signed_in(self.client, ("hoa.nguyen@minhhoa.test", "mat-khau-hoa"))
        self.assertEqual(self.client.get("/api/gateway/me").json()["role"], "admin")

    def test_tampered_cookie_and_logout_end_the_session(self):
        signed_in(self.client)
        token = self.client.cookies.get(COOKIE)
        payload, signature = token.split(".")
        forged = payload[:-2] + ("AA" if payload[-2:] != "AA" else "BB") + "." + signature
        for value, status in ((forged, 401), (token + "x", 401), (token, 200)):
            self.client.cookies.clear()
            self.client.cookies.set(COOKIE, value)
            self.assertEqual(self.client.get("/api/gateway/me").status_code, status)

    def test_logout_clears_the_cookie(self):
        signed_in(self.client)
        self.assertEqual(self.client.get("/api/gateway/me").status_code, 200)
        logout = self.client.post("/api/gateway/logout")
        self.assertIn(f'{COOKIE}=""', logout.headers["set-cookie"])
        self.assertEqual(self.client.get("/api/gateway/me").status_code, 401)

    def test_every_gateway_api_needs_a_session(self):
        self.assertEqual(self.client.get("/api/gateway/me").status_code, 401)
        self.assertEqual(self.client.post("/api/gateway/audit", data={"kind": "che_het"},
                                          files={"ban_nhap": ("a", b"x")}).status_code, 401)
        self.assertEqual(self.client.post(f"/api/gateway/runs/{'a' * 32}/fix").status_code, 401)
        self.assertEqual(self.client.get(f"/api/gateway/runs/{'a' * 32}/export").status_code, 401)

    def test_missing_session_key_is_a_server_error_not_an_open_door(self):
        client = app_for(self.root, env={"GATEWAY_PASSWORD_LAN": "mat-khau-lan"})
        response = client.post("/api/gateway/login", json={"email": LAN[0], "password": LAN[1]})
        self.assertEqual(response.status_code, 503)

    def test_cross_site_post_is_refused(self):
        response = self.client.post("/api/gateway/login", json={"email": LAN[0], "password": LAN[1]},
                                    headers={"origin": "http://evil.test"})
        self.assertEqual(response.status_code, 403)


@NEEDS_DATA
class Audit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(tempfile.mkdtemp())
        gateway_audit.init_policy(SEED, out=cls.root / "data" / "private" / "gateway_policy")
        cls.sets = {"nhay_cam": export_gateway.bundle(SEED, "nhay_cam", version="v3_3"),
                    "che_het": export_gateway.bundle(SEED, "che_het")}
        cls.client = signed_in(app_for(cls.root))
        cls.audits = {kind: upload(cls.client, kind, files) for kind, files in cls.sets.items()}
        cls.fixes = {kind: cls.client.post(f"/api/gateway/runs/{cls.audits[kind].json()['run_id']}/fix")
                     for kind in cls.sets}

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.root)

    def test_two_key_demo_gives_the_numbers_of_phase_ui8(self):
        body = self.audits["nhay_cam"].json()
        metrics = body["metrics"]
        self.assertEqual((body["result"], body["passed"]), ("Chưa đạt", False))
        self.assertEqual((metrics["violations"], metrics["schema_flags"], metrics["strongest"], metrics["hits"]),
                         (448, 1959, "ppr_pagerank", 61))
        self.assertAlmostEqual(metrics["retained_ordinary_fraction"], 0.8793715604473638)
        self.assertAlmostEqual(metrics["median_relative_error"], 0.07142857142857142)
        self.assertEqual(len(body["reasons"]), 2)
        self.assertEqual(body["exposed_count"], 61)
        self.assertTrue(all(re.fullmatch(r"ANO_\d{5}", key) for key in body["exposed"]))

    def test_two_key_fix_passes(self):
        body = self.fixes["nhay_cam"].json()
        self.assertEqual((body["result"], body["metrics"]["violations"], body["metrics"]["schema_flags"]), ("Đạt", 0, 0))
        self.assertEqual([step["step"] for step in body["steps"]], ["relabel"])
        self.assertEqual(body["steps"][0]["changed"], 1959)

    def test_full_mask_demo_gives_the_numbers_of_phase_ui8(self):
        body = self.audits["che_het"].json()
        metrics = body["metrics"]
        self.assertEqual(body["result"], "Chưa đạt")
        self.assertEqual((metrics["strongest"], metrics["hits"], metrics["threshold"]), ("jaccard", 196, 0.09))
        self.assertAlmostEqual(metrics["wilson_95"][1], 0.365192715402864)
        self.assertEqual(metrics["queries"], {"exact": 9, "coarse": 0, "lost": 0})
        self.assertEqual(body["exposed_count"], 196)

    def test_full_mask_fix_stops_at_step_one(self):
        body = self.fixes["che_het"].json()
        self.assertEqual((body["result"], body["metrics"]["hits"]), ("Đạt", 25))
        self.assertAlmostEqual(body["metrics"]["wilson_95"][1], 0.060785162940953735)
        self.assertEqual([step["step"] for step in body["steps"]], ["generalize"])

    def test_export_returns_only_the_fixed_draft_of_a_passing_run(self):
        run_id = self.audits["che_het"].json()["run_id"]
        response = self.client.get(f"/api/gateway/runs/{run_id}/export")
        self.assertEqual(response.status_code, 200)
        self.assertIn('filename="ban_nhap_da_sua.tsv"', response.headers["content-disposition"])
        rows = [line.split("\t") for line in response.text.splitlines()]
        self.assertTrue(rows and all(len(row) == 3 for row in rows))
        self.assertIn("YEAR_RANGE_", response.text)
        saved = json.loads((self.root / "data/private/gateway_runs" / run_id / "run.json").read_bytes())
        self.assertEqual(saved["account"], LAN[0])
        self.assertEqual(len(saved["exports"]), 1)
        self.assertTrue(saved["created_at"])

    def test_responses_never_carry_codes_profiles_source_ids_or_mapping_rows(self):
        for response in (*self.audits.values(), *self.fixes.values()):
            self.assertIsNone(LEAKS.search(response.text))
            self.assertNotIn("anh_xa", json.dumps(response.json()["metrics"]))

    def test_export_is_blocked_before_fix(self):
        response = upload(self.client, "nhay_cam", self.sets["nhay_cam"])
        export = self.client.get(f"/api/gateway/runs/{response.json()['run_id']}/export")
        self.assertEqual(export.status_code, 409)

    def test_export_is_blocked_when_the_result_after_fix_fails(self):
        root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, root)
        policy = root / "data" / "private" / "gateway_policy"
        gateway_audit.init_policy(SEED, out=policy)
        (policy / "policy.json").write_text(json.dumps({"full_mask_threshold": 0.05}), encoding="utf-8")
        client = signed_in(app_for(root))
        run_id = upload(client, "che_het", self.sets["che_het"]).json()["run_id"]
        fixed = client.post(f"/api/gateway/runs/{run_id}/fix").json()
        self.assertEqual(fixed["result"], "Chưa đạt")
        self.assertEqual([step["step"] for step in fixed["steps"]], ["generalize", "rare_values"])
        self.assertIn("vượt ngưỡng 5,0%", fixed["reasons"][0])
        self.assertEqual(client.get(f"/api/gateway/runs/{run_id}/export").status_code, 409)

    def test_another_account_cannot_fix_or_download_the_run(self):
        run_id = self.audits["nhay_cam"].json()["run_id"]
        other = signed_in(app_for(self.root), QUAN)
        self.assertEqual(other.post(f"/api/gateway/runs/{run_id}/fix").status_code, 404)
        self.assertEqual(other.get(f"/api/gateway/runs/{run_id}/export").status_code, 404)
        self.assertEqual(other.get("/api/gateway/runs/../export").status_code, 404)

    def test_relation_policy_with_a_changed_label_is_refused_and_named(self):
        files = dict(self.sets["che_het"])
        files["quan_he.csv"] = files["quan_he.csv"].replace(b"salary_band,nhay_cam,", b"salary_band,thuong,")
        response = upload(self.client, "che_het", files)
        self.assertEqual(response.status_code, 422)
        body = response.json()
        self.assertEqual(body["error"], "policy")
        self.assertIn("salary_band", body["detail"])
        self.assertEqual(body["differences"], [{"quan_he": "salary_band", "cot": "loai", "da_duyet": "nhay_cam",
                                                "tai_len": "thuong"}])

    def test_wrong_kind_and_bad_rows_are_explained(self):
        response = upload(self.client, "che_het", self.sets["nhay_cam"])
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["error"], "policy")
        files = dict(self.sets["che_het"])
        files["kg_goc.tsv"] += b"NV0001\thas_skill\n"
        response = upload(self.client, "che_het", files)
        self.assertEqual((response.status_code, response.json()["error"]), (422, "format"))
        self.assertIn("3 cột", response.json()["detail"])

    def test_oversized_file_is_refused(self):
        client = signed_in(app_for(self.root, limits={"file_bytes": 1000}))
        response = upload(client, "che_het", self.sets["che_het"])
        self.assertEqual(response.status_code, 413)
        self.assertIn("ban_nhap.tsv", response.json()["detail"])


if __name__ == "__main__":
    unittest.main()

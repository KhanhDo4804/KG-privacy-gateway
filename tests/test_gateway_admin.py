"""Gateway admin API (phần A): role check, log, run lists and the per-person evidence exception."""
import json
from pathlib import Path
import re
import shutil
import tempfile
import unittest

from fastapi.testclient import TestClient

from risk_engine import export_gateway, gateway_audit
from tests.test_gateway_api import NV1, NEEDS_DATA, NV2, SEED, app_for, assert_no_demo_names, signed_in, upload

ADMIN = ("admin", "mat-khau-hoa")
NO_CODES = re.compile(r"NV\d{4}|PUB_|SRC_")
ADMIN_GETS = ("/api/gateway/admin/summary", "/api/gateway/admin/runs", "/api/gateway/admin/accounts", "/api/gateway/admin/log")


def log_lines(root: Path) -> list[dict]:
    path = root / "data/private/gateway_log.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.is_file() else []


class AdminAccess(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root)
        self.user = app_for(self.root)
        self.admin = TestClient(self.user.app)

    def test_admin_api_is_hidden_from_users_and_needs_a_session(self):
        for path in ADMIN_GETS:
            self.assertEqual(self.user.get(path).status_code, 401, path)
        signed_in(self.user)
        for path in (*ADMIN_GETS, "/api/gateway/admin/runs/" + "0" * 32,
                     "/api/gateway/admin/runs/" + "0" * 32 + "/people/ANO_00001"):
            response = self.user.get(path)
            self.assertEqual(response.status_code, 404, path)
            self.assertEqual(response.json()["detail"], "Không tìm thấy.")
        signed_in(self.admin, ADMIN)
        for path in ADMIN_GETS:
            response = self.admin.get(path)
            self.assertEqual(response.status_code, 200, path)
            self.assertEqual(response.headers["cache-control"], "no-store")

    def test_sign_in_and_out_are_logged_append_only(self):
        self.user.post("/api/gateway/login", json={"email": NV1[0], "password": "sai"})
        signed_in(self.user)
        self.user.post("/api/gateway/logout")
        lines = log_lines(self.root)
        self.assertEqual([line["action"] for line in lines], ["login_failed", "login", "logout"])
        for line in lines:
            self.assertEqual(set(line) >= {"at", "account", "role", "action", "run_id"}, True)
            self.assertEqual(line["account"], NV1[0])
        signed_in(self.admin, ADMIN)
        self.assertEqual(log_lines(self.root)[:3], lines)

    def test_log_is_paged_newest_first(self):
        for _ in range(5):
            signed_in(self.user)
        signed_in(self.admin, ADMIN)
        body = self.admin.get("/api/gateway/admin/log", params={"limit": 2}).json()
        self.assertEqual((body["total"], len(body["items"])), (6, 2))
        self.assertEqual((body["items"][0]["account"], body["items"][0]["name"]), (ADMIN[0], "Admin"))
        rest = self.admin.get("/api/gateway/admin/log", params={"offset": 2, "limit": 10}).json()
        self.assertEqual(len(rest["items"]), 4)
        self.assertTrue(all(item["account"] == NV1[0] for item in rest["items"]))
        self.assertEqual(self.admin.get("/api/gateway/admin/log", params={"limit": 0}).status_code, 422)

    def test_retired_admin_routes(self):
        signed_in(self.admin, ADMIN)
        for path in ("public-kg", "reference/full-mask-ladder"):
            self.assertEqual(self.admin.get("/api/gateway/admin/" + path).status_code, 404)


@NEEDS_DATA
class AdminRuns(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(tempfile.mkdtemp())
        gateway_audit.init_policy(SEED, out=cls.root / "data" / "private" / "gateway_policy")
        sets = {"nhay_cam": export_gateway.bundle(SEED, "nhay_cam", version="v3_3")}
        cls.files = sets
        cls.mappings = {kind: dict(line.split("\t") for line in files["anh_xa.tsv"].decode().splitlines())
                        for kind, files in sets.items()}
        cls.user = signed_in(app_for(cls.root))
        cls.audits = {kind: upload(cls.user, kind, files).json() for kind, files in sets.items()}
        cls.ids = {kind: body["run_id"] for kind, body in cls.audits.items()}
        cls.fixes = {kind: cls.user.post(f"/api/gateway/runs/{run_id}/fix").json() for kind, run_id in cls.ids.items()}
        assert cls.user.get(f"/api/gateway/runs/{cls.ids['nhay_cam']}/export").status_code == 200
        cls.admin = signed_in(TestClient(cls.user.app), ADMIN)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.root)

    def person(self, kind, target, stage="audit"):
        return self.admin.get(f"/api/gateway/admin/runs/{self.ids[kind]}/people/{target}", params={"stage": stage})

    def test_summary_counts_runs_by_kind(self):
        body = self.admin.get("/api/gateway/admin/summary").json()
        self.assertEqual((body["runs"], body["accounts"]), (1, 1))
        self.assertEqual(body["by_kind"]["nhay_cam"]["status"]["exported"], 1)
        self.assertNotIn("che_het", body["by_kind"])
        self.assertNotIn("threshold", body["settings"])
        self.assertEqual({run["run_id"] for run in body["recent"]}, set(self.ids.values()))

    def test_runs_of_every_account_with_gate_numbers_before_and_after_fix(self):
        runs = {run["kind"]: run for run in self.admin.get("/api/gateway/admin/runs").json()["runs"]}
        two = runs["nhay_cam"]
        self.assertEqual((two["account"]["name"], two["status"]), ("Nhân viên 1", "exported"))
        self.assertEqual((two["audit"]["metrics"]["violations"], two["audit"]["metrics"]["hits"]), (448, 61))
        self.assertEqual((two["fix"]["result"], two["fix"]["metrics"]["violations"]), ("Đạt", 0))

    def test_run_detail_has_the_nine_methods(self):
        two = self.admin.get(f"/api/gateway/admin/runs/{self.ids['nhay_cam']}").json()
        self.assertEqual(two["audit"]["methods"]["ppr_pagerank"]["hits"], 61)
        self.assertEqual(len(two["audit"]["exposed"]), 61)
        self.assertEqual(len(two["audit"]["methods"]), 9)

    def test_person_evidence_marks_the_correct_candidate_with_name_and_code(self):
        directory = export_gateway.admin_side(SEED)["employee_names"]
        codes = {name: code for code, name in directory.items()}
        for kind in self.ids:
            target = self.audits[kind]["exposed"][0]
            response = self.person(kind, target)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.headers["cache-control"], "no-store")
            body = response.json()
            self.assertTrue(body["exposed"])
            first = body["graph"]["candidates"][0]
            self.assertTrue(first["truth"] and first["rank"] == 1)
            key = self.mappings[kind][target]
            self.assertEqual(first["label"], f"{key} ({codes[key]})")
            self.assertEqual(len(body["methods"]), 9)
            strongest = next(row for row in body["methods"] if row["method"] == body["strongest"])
            self.assertTrue(strongest["hit"])
            self.assertEqual(strongest["top1"], first["label"])
            self.assertEqual(strongest["truth"]["rank"], 1)
            self.assertTrue(body["graph"]["values"])
            self.assertTrue(all(0 <= link < len(body["graph"]["values"]) for c in body["graph"]["candidates"] for link in c["links"]))
            # Ngữ cảnh: vài ứng viên khác và mã ẩn danh khác cùng giá trị, không bao giờ là người đúng hay mã đang xem.
            graph = body["graph"]
            others, keys = graph["other_candidates"], graph["other_keys"]
            self.assertTrue(others and keys)
            self.assertLessEqual((len(others), len(keys)), (8, 6))
            shown = {c["label"] for c in graph["candidates"]}
            self.assertFalse({o["label"] for o in others} & (shown | {first["label"]}))
            self.assertTrue(all(o["rank"] is None or o["rank"] > 5 for o in others))
            self.assertTrue(all(re.fullmatch(r"ANO_\d{5}", k["id"]) and k["id"] != target for k in keys))
            for node in (*others, *keys):
                self.assertTrue(node["links"])
                self.assertTrue(all(0 <= link < len(graph["values"]) for link in node["links"]))
            self.assertTrue(all(v["named"] + v["masked"] <= v["degree"] for v in graph["values"]))
            self.assertIsNone(re.search(r"PUB_|SRC_", response.text))

    def test_person_after_fix_and_unknown_keys(self):
        target = self.audits["nhay_cam"]["exposed"][0]
        self.assertFalse(self.person("nhay_cam", target, "fix").json()["exposed"])
        before = len(log_lines(self.root))
        self.assertEqual(self.person("nhay_cam", "ANO_99999").status_code, 404)
        self.assertEqual(self.person("nhay_cam", "../run.json").status_code, 404)
        self.assertEqual(self.person("nhay_cam", target, "goc").status_code, 404)
        self.assertEqual(len(log_lines(self.root)), before)

    def test_users_cannot_see_people_and_every_admin_view_is_one_log_line(self):
        target = self.audits["nhay_cam"]["exposed"][1]
        other = signed_in(TestClient(self.user.app), NV2)
        for client in (self.user, other):
            response = client.get(f"/api/gateway/admin/runs/{self.ids['nhay_cam']}/people/{target}")
            self.assertEqual(response.status_code, 404)
            assert_no_demo_names(self, response)
        views = lambda: [line for line in log_lines(self.root) if line["action"] == "view_person"]
        start = len(views())
        self.person("nhay_cam", target)
        self.person("nhay_cam", target)
        added = views()[start:]
        self.assertEqual(len(added), 2)
        self.assertEqual({(line["account"], line["run_id"], line["target"], line["stage"]) for line in added},
                         {(ADMIN[0], self.ids["nhay_cam"], target, "audit")})

    def test_admin_reads_uploaded_files_and_every_view_is_one_log_line(self):
        run_id = self.ids["nhay_cam"]
        path = f"/api/gateway/admin/runs/{run_id}/files/"
        self.assertEqual(set(self.admin.get(f"/api/gateway/admin/runs/{run_id}").json()["uploaded_files"]), {"ban_nhap", "anh_xa", "kg_goc"})
        for client in (self.user, signed_in(TestClient(self.user.app), NV2)):
            self.assertEqual(client.get(path + "anh_xa").status_code, 404)
        self.assertEqual(TestClient(self.user.app).get(path + "anh_xa").status_code, 401)
        start = len(log_lines(self.root))
        for field in ("ban_nhap", "anh_xa", "kg_goc"):
            response = self.admin.get(path + field)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.headers["cache-control"], "no-store")
            self.assertEqual(response.content, self.files["nhay_cam"][f"{field}.tsv"])
        self.assertEqual([(line["action"], line["account"], line["run_id"], line["file"]) for line in log_lines(self.root)[start:]],
                         [("view_file", ADMIN[0], run_id, f"{field}.tsv") for field in ("ban_nhap", "anh_xa", "kg_goc")])
        self.assertEqual(self.admin.get(path + "quan_he").status_code, 404)
        self.assertEqual(self.admin.get("/api/gateway/admin/runs/" + "0" * 32 + "/files/anh_xa").status_code, 404)

    def test_log_holds_the_run_actions_and_no_codes(self):
        lines = log_lines(self.root)
        actions = {(line["action"], line["run_id"]) for line in lines if line["account"] == NV1[0]}
        for kind, run_id in self.ids.items():
            self.assertIn(("audit", run_id), actions)
            self.assertIn(("fix", run_id), actions)
        self.assertIn(("export", self.ids["nhay_cam"]), actions)
        self.assertIsNone(NO_CODES.search((self.root / "data/private/gateway_log.jsonl").read_text(encoding="utf-8")))

    def test_other_admin_endpoints_never_carry_names_or_codes(self):
        self.person("nhay_cam", self.audits["nhay_cam"]["exposed"][0])
        paths = (*ADMIN_GETS, *(f"/api/gateway/admin/runs/{run_id}" for run_id in self.ids.values()))
        for path in paths:
            response = self.admin.get(path)
            self.assertEqual(response.status_code, 200, path)
            self.assertIsNone(NO_CODES.search(response.text), path)
            assert_no_demo_names(self, response)
        for body in (*self.audits.values(), *self.fixes.values()):
            self.assertNotIn("mrr", body["methods"]["ppr_pagerank"])


if __name__ == "__main__":
    unittest.main()

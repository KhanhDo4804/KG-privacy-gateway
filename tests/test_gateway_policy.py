"""Gateway admin API (phần B): policy with versions, exceptions, and the public KG view."""
import json
from pathlib import Path
import re
import shutil
import tempfile
import unittest

from fastapi.testclient import TestClient

from audit_demo.gateway_policy import csv_bytes
from risk_engine import export_gateway, gateway_audit
from tests.test_gateway_admin import HOA, log_lines
from tests.test_gateway_api import LAN, NEEDS_DATA, QUAN, SEED, app_for, signed_in, upload

HEADER = "quan_he,loai,nguoi_ngoai_biet,kieu_dau,kieu_duoi,chieu_xuoi\n"
SMALL = (HEADER + "belongs_to_department,thuong,co,employee,department,\n"
         "department_has_member,thuong,co,department,employee,belongs_to_department\n"
         "salary_band,nhay_cam,khong,employee,salary_band,\n").encode("utf-8")


def small_policy(root: Path) -> Path:
    folder = root / "data" / "private" / "gateway_policy"
    for kind in ("nhay_cam", "che_het"):
        (folder / kind).mkdir(parents=True)
        (folder / kind / "quan_he.csv").write_bytes(SMALL)
    (folder / "policy.json").write_text(json.dumps({"full_mask_threshold": 0.09, "version": 1}), encoding="utf-8")
    return folder


class PolicyApi(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root)
        self.folder = small_policy(self.root)
        self.user = signed_in(app_for(self.root))
        self.admin = signed_in(TestClient(self.user.app), HOA)

    def put(self, **body):
        return self.admin.put("/api/gateway/admin/policy", json=body)

    def test_admin_reads_all_five_columns_users_read_only(self):
        body = self.admin.get("/api/gateway/admin/policy").json()
        self.assertEqual((body["version"], body["threshold"], body["threshold_max"]), (1, 0.09, 0.09))
        self.assertEqual(set(body["relations"]["nhay_cam"][0]), {"quan_he", "loai", "nguoi_ngoai_biet", "kieu_dau", "kieu_duoi", "chieu_xuoi"})
        self.assertEqual(body["editable"], {"loai": ["thuong", "nhay_cam", "danh_muc"]})
        self.assertEqual(self.user.get("/api/gateway/admin/policy").status_code, 404)
        self.assertEqual(self.user.put("/api/gateway/admin/policy", json={"version": 1, "threshold": 0.05}).status_code, 404)
        mine = self.user.get("/api/gateway/policy").json()
        self.assertEqual((mine["version"], mine["threshold"]), (1, 0.09))
        self.assertNotIn("editable", mine)
        self.assertEqual(self.user.get("/api/gateway/policy/che_het/quan_he.csv").content, SMALL)

    def test_threshold_only_tighter_bumps_version_and_logs_old_to_new(self):
        for bad in (0.1, 0, -0.01):
            self.assertEqual(self.put(version=1, threshold=bad).status_code, 422, bad)
        response = self.put(version=1, threshold=0.06)
        self.assertEqual(response.status_code, 200)
        self.assertEqual((response.json()["version"], response.json()["threshold"]), (2, 0.06))
        self.assertEqual(json.loads((self.folder / "policy.json").read_bytes())["full_mask_threshold"], 0.06)
        entry = [line for line in log_lines(self.root) if line["action"] == "policy_change"][-1]
        self.assertEqual((entry["account"], entry["version_from"], entry["version_to"]), (HOA[0], 1, 2))
        self.assertEqual(entry["changes"], ["Ngưỡng bản che hết 9,0% → 6,0%"])
        self.assertEqual(self.put(version=1, threshold=0.05).status_code, 409)
        same = self.put(version=2, threshold=0.06)
        self.assertEqual((same.json()["version"], same.json()["changes"]), (2, []))
        self.assertEqual(len([line for line in log_lines(self.root) if line["action"] == "policy_change"]), 1)
        history = self.admin.get("/api/gateway/admin/policy").json()["history"]
        self.assertEqual(history[0]["changes"], ["Ngưỡng bản che hết 9,0% → 6,0%"])

    def test_relation_edits_keep_reverse_relations_in_step_and_only_loai(self):
        refused = self.put(version=1, relations={"nhay_cam": [{"quan_he": "belongs_to_department", "nguoi_ngoai_biet": "khong"}]})
        self.assertEqual(refused.status_code, 422)
        self.assertIn("mô tả kênh công khai; KG demo dựng sẵn theo mô hình kênh, chưa đổi theo cột này", refused.json()["detail"])
        self.assertEqual(self.put(version=1, relations={"nhay_cam": [{"quan_he": "belongs_to_department", "loai": "nhay_cam",
                                                                      "nguoi_ngoai_biet": "co"}]}).status_code, 422)
        self.assertEqual(json.loads((self.folder / "policy.json").read_bytes())["version"], 1)
        response = self.put(version=1, relations={"nhay_cam": [{"quan_he": "belongs_to_department", "loai": "nhay_cam"}]})
        self.assertEqual(response.status_code, 200, response.text)
        rows = {row["quan_he"]: row for row in response.json()["relations"]["nhay_cam"]}
        self.assertEqual(rows["department_has_member"]["loai"], "nhay_cam")
        self.assertEqual(rows["belongs_to_department"]["nguoi_ngoai_biet"], "co")
        texts = [change["text"] for change in response.json()["changes"]]
        self.assertIn("nhay_cam · department_has_member · loai: thuong → nhay_cam", texts)
        self.assertEqual(len(texts), 2)
        self.assertEqual((self.folder / "che_het" / "quan_he.csv").read_bytes(), SMALL)
        stored = (self.folder / "nhay_cam" / "quan_he.csv").read_bytes()
        self.assertEqual(stored, csv_bytes(response.json()["relations"]["nhay_cam"]))
        for edit in ({"quan_he": "salary_band", "kieu_duoi": "x"}, {"quan_he": "khong_co", "loai": "thuong"},
                     {"quan_he": "salary_band", "loai": "bi_mat"}):
            self.assertEqual(self.put(version=2, relations={"che_het": [edit]}).status_code, 422, edit)

    def test_policy_change_is_same_site_only(self):
        response = self.admin.put("/api/gateway/admin/policy", json={"version": 1, "threshold": 0.05},
                                  headers={"origin": "https://evil.example"})
        self.assertEqual(response.status_code, 403)


@NEEDS_DATA
class PolicyAndExceptions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sets = {"nhay_cam": export_gateway.bundle(SEED, "nhay_cam", version="v3_3"),
                    "che_het": export_gateway.bundle(SEED, "che_het")}

    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root)
        gateway_audit.init_policy(SEED, out=self.root / "data" / "private" / "gateway_policy")
        self.user = signed_in(app_for(self.root))
        self.admin = signed_in(TestClient(self.user.app), HOA)

    def threshold(self, value):
        version = self.admin.get("/api/gateway/admin/policy").json()["version"]
        self.assertEqual(self.admin.put("/api/gateway/admin/policy", json={"version": version, "threshold": value}).status_code, 200)

    def test_tighter_threshold_sends_the_ladder_to_step_two(self):
        self.threshold(0.06)
        audit = upload(self.user, "che_het", self.sets["che_het"]).json()
        self.assertEqual(audit["metrics"]["threshold"], 0.06)
        fixed = self.user.post(f"/api/gateway/runs/{audit['run_id']}/fix").json()
        self.assertEqual([step["step"] for step in fixed["steps"]], ["generalize", "rare_values"])
        self.assertEqual([step["passed"] for step in fixed["steps"]], [False, True])
        self.assertEqual((fixed["result"], fixed["metrics"]["hits"]), ("Đạt", 22))
        self.assertAlmostEqual(fixed["metrics"]["wilson_95"][1], 0.05489161363033859)
        run = json.loads((self.root / "data/private/gateway_runs" / audit["run_id"] / "run.json").read_bytes())
        self.assertEqual((run["policy_version"], run["fix"]["policy_version"]), (2, 2))

    def test_fix_is_refused_after_a_policy_change_and_old_relation_files_are_rejected(self):
        audit = upload(self.user, "nhay_cam", self.sets["nhay_cam"]).json()
        policy = self.admin.get("/api/gateway/admin/policy").json()
        self.assertEqual(self.admin.put("/api/gateway/admin/policy", json={"version": policy["version"], "relations": {
            "nhay_cam": [{"quan_he": "born_in", "loai": "nhay_cam"}]}}).status_code, 200)
        response = self.user.post(f"/api/gateway/runs/{audit['run_id']}/fix")
        self.assertEqual(response.status_code, 409)
        self.assertIn("phiên bản 1 sang 2", response.json()["detail"])
        again = upload(self.user, "nhay_cam", self.sets["nhay_cam"])
        self.assertEqual((again.status_code, again.json()["error"]), (422, "policy"))
        self.assertEqual(again.json()["differences"], [{"quan_he": "born_in", "cot": "loai", "da_duyet": "nhay_cam", "tai_len": "thuong"}])
        current = self.user.get("/api/gateway/policy/nhay_cam/quan_he.csv").content
        fresh = upload(self.user, "nhay_cam", {**self.sets["nhay_cam"], "quan_he.csv": current})
        self.assertEqual(fresh.status_code, 200)

    def test_exception_flow_from_request_to_marked_export(self):
        self.threshold(0.05)
        audit = upload(self.user, "che_het", self.sets["che_het"]).json()
        run_id = audit["run_id"]
        base = f"/api/gateway/runs/{run_id}"
        self.assertEqual(self.user.post(f"{base}/exception", json={"reason": "Cần gửi gấp cho kiểm toán."}).status_code, 409)
        fixed = self.user.post(f"{base}/fix").json()
        self.assertEqual(fixed["result"], "Chưa đạt")
        self.assertEqual(self.user.get(f"{base}/export").status_code, 409)
        self.assertEqual(self.user.post(f"{base}/exception", json={"reason": "ngắn"}).status_code, 422)
        reason = "Gửi đơn vị kiểm toán độc lập theo hợp đồng bảo mật."
        request = self.user.post(f"{base}/exception", json={"reason": reason})
        self.assertEqual(request.json()["status"], "pending")
        self.assertEqual(self.user.post(f"{base}/exception", json={"reason": reason}).status_code, 409)
        other = signed_in(TestClient(self.user.app), QUAN)
        self.assertEqual(other.post(f"{base}/exception", json={"reason": reason}).status_code, 404)
        self.assertEqual(self.user.post(f"/api/gateway/admin/exceptions/{run_id}", json={"decision": "approve"}).status_code, 404)

        listed = self.admin.get("/api/gateway/admin/exceptions").json()
        self.assertEqual((listed["pending"], listed["exceptions"][0]["exception"]["reason"]), (1, reason))
        self.assertEqual(self.admin.get("/api/gateway/admin/summary").json()["exceptions_pending"], 1)
        rejected = self.admin.post(f"/api/gateway/admin/exceptions/{run_id}", json={"decision": "reject", "note": "Bớt trường trước."})
        self.assertEqual(rejected.json()["status"], "exception_rejected")
        self.assertEqual(self.user.get(f"{base}/export").status_code, 409)
        self.assertEqual(self.user.get(f"{base}/exception").json()["note"], "Bớt trường trước.")
        self.user.post(f"{base}/exception", json={"reason": reason + " Lần hai."})
        approved = self.admin.post(f"/api/gateway/admin/exceptions/{run_id}", json={"decision": "approve", "note": "Theo hợp đồng số 12."})
        self.assertEqual(approved.json()["status"], "exception_approved")
        self.assertEqual(self.admin.post(f"/api/gateway/admin/exceptions/{run_id}", json={"decision": "reject"}).status_code, 409)

        export = self.user.get(f"{base}/export")
        self.assertEqual(export.status_code, 200)
        self.assertIn('filename="ban_nhap_da_sua_ngoai_le.tsv"', export.headers["content-disposition"])
        first, rest = export.content.split(b"\n", 1)
        self.assertTrue(first.decode("utf-8").startswith("# XUẤT THEO NGOẠI LỆ: bản này CHƯA ĐẠT"))
        self.assertEqual(rest, (self.root / "data/private/gateway_runs" / run_id / "ban_nhap_da_sua.tsv").read_bytes())
        actions = [line["action"] for line in log_lines(self.root) if line["run_id"] == run_id]
        self.assertEqual(actions, ["audit", "fix", "exception_request", "exception_reject", "exception_request",
                                   "exception_approve", "export"])
        self.assertTrue([line for line in log_lines(self.root) if line["action"] == "export"][-1]["exception"])

    def test_public_kg_totals_and_bounded_subgraph_without_links_to_employees(self):
        self.assertEqual(self.user.get("/api/gateway/admin/public-kg").status_code, 404)
        response = self.admin.get("/api/gateway/admin/public-kg")
        body = response.json()
        self.assertEqual(body["totals"]["by_exposure"], {"low": 1648, "mid": 2091, "high": 2504})
        self.assertEqual((body["exposure"], body["totals"]["profiles"]), ("mid", 2091))
        self.assertEqual(sum(body["totals"]["edges_by_relation"].values()), body["totals"]["edges"])
        self.assertEqual(sum(body["totals"]["profiles_by_channel"].values()), 2091)
        graph = body["subgraph"]
        self.assertLessEqual(len(graph["nodes"]), 150)
        ids = {node["id"] for node in graph["nodes"]}
        self.assertTrue(all(edge["source"] in ids and edge["target"] in ids for edge in graph["edges"]))
        self.assertTrue(all(node["label"] == node["id"] for node in graph["nodes"] if node["type"] == "public_person"))
        self.assertIsNone(re.search(r"NV\d{4}|SRC_|employee_id|pub_id", response.text))
        profile = next(node["id"] for node in graph["nodes"] if node["type"] == "public_person")
        focused = self.admin.get("/api/gateway/admin/public-kg", params={"focus": profile, "limit": 30, "exposure": "high"}).json()
        self.assertEqual((focused["subgraph"]["focus"], focused["exposure"]), (profile, "high"))
        self.assertLessEqual(len(focused["subgraph"]["nodes"]), 30)
        self.assertEqual(self.admin.get("/api/gateway/admin/public-kg", params={"focus": "KHONG_CO"}).status_code, 404)
        self.assertEqual(self.admin.get("/api/gateway/admin/public-kg", params={"limit": 5}).status_code, 422)


if __name__ == "__main__":
    unittest.main()

"""Gateway admin API (phần B): policy with versions, exceptions, and the public KG view."""
from tests.test_gateway_api import low_utility_draft
import json
from pathlib import Path
import re
import shutil
import tempfile
import unittest

from fastapi.testclient import TestClient

from audit_demo.gateway_policy import csv_bytes
from risk_engine import export_gateway, gateway_audit
from tests.test_gateway_admin import ADMIN, log_lines
from tests.test_gateway_api import NV1, NEEDS_DATA, NV2, SEED, app_for, assert_no_demo_names, demo_employee_names, signed_in, upload

HEADER = "quan_he,loai,nguoi_ngoai_biet,kieu_dau,kieu_duoi,chieu_xuoi\n"
SMALL = (HEADER + "belongs_to_department,thuong,co,employee,department,\n"
         "department_has_member,thuong,co,department,employee,belongs_to_department\n"
         "salary_band,nhay_cam,khong,employee,salary_band,\n").encode("utf-8")


def small_policy(root: Path) -> Path:
    """One relation table for both kinds of data."""
    folder = root / "data" / "private" / "gateway_policy"
    folder.mkdir(parents=True)
    (folder / "quan_he.csv").write_bytes(SMALL)
    (folder / "policy.json").write_text(json.dumps({"full_mask_threshold": 0.09, "version": 1}), encoding="utf-8")
    return folder


class PolicyApi(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root)
        self.folder = small_policy(self.root)
        self.user = signed_in(app_for(self.root))
        self.admin = signed_in(TestClient(self.user.app), ADMIN)

    def put(self, **body):
        return self.admin.put("/api/gateway/admin/policy", json=body)

    def test_admin_reads_all_five_columns_users_read_only(self):
        body = self.admin.get("/api/gateway/admin/policy").json()
        self.assertEqual(body["version"], 1)
        self.assertNotIn("threshold", body)
        self.assertEqual(set(body["relations"][0]), {"quan_he", "loai", "nguoi_ngoai_biet", "kieu_dau", "kieu_duoi", "chieu_xuoi"})
        self.assertEqual([row["quan_he"] for row in body["relations"]], ["belongs_to_department", "department_has_member", "salary_band"])
        self.assertEqual(body["editable"], {"loai": ["thuong", "nhay_cam", "danh_muc"]})
        self.assertEqual(self.user.get("/api/gateway/admin/policy").status_code, 404)
        self.assertEqual(self.user.put("/api/gateway/admin/policy", json={"version": 1, "relations": []}).status_code, 404)
        mine = self.user.get("/api/gateway/policy").json()
        self.assertEqual(mine["version"], 1)
        self.assertNotIn("editable", mine)
        self.assertEqual(self.user.get("/api/gateway/policy/quan_he.csv").content, SMALL)
        # The old per-kind address returns the same one table.
        for kind in ("nhay_cam", "che_het"):
            self.assertEqual(self.user.get(f"/api/gateway/policy/{kind}/quan_he.csv").content, SMALL)
        self.assertEqual(self.user.get("/api/gateway/policy/khac/quan_he.csv").status_code, 404)

    def test_retired_threshold_is_rejected(self):
        self.assertEqual(self.put(version=1, threshold=0.06).status_code, 422)
        self.assertEqual(self.admin.get("/api/gateway/admin/policy").json()["version"], 1)

    def test_relation_edits_keep_reverse_relations_in_step_and_only_loai(self):
        refused = self.put(version=1, relations=[{"quan_he": "belongs_to_department", "nguoi_ngoai_biet": "khong"}])
        self.assertEqual(refused.status_code, 422)
        self.assertIn("Cột nguoi_ngoai_biet chỉ để xem.", refused.json()["detail"])
        self.assertEqual(self.put(version=1, relations=[{"quan_he": "belongs_to_department", "loai": "nhay_cam",
                                                         "nguoi_ngoai_biet": "co"}]).status_code, 422)
        # Edits grouped per kind, as before the policy became one table, are refused.
        self.assertEqual(self.put(version=1, relations={"nhay_cam": [{"quan_he": "belongs_to_department", "loai": "nhay_cam"}]}).status_code, 422)
        self.assertEqual(json.loads((self.folder / "policy.json").read_bytes())["version"], 1)
        response = self.put(version=1, relations=[{"quan_he": "belongs_to_department", "loai": "nhay_cam"}])
        self.assertEqual(response.status_code, 200, response.text)
        rows = {row["quan_he"]: row for row in response.json()["relations"]}
        self.assertEqual(rows["department_has_member"]["loai"], "nhay_cam")
        self.assertEqual(rows["belongs_to_department"]["nguoi_ngoai_biet"], "co")
        texts = [change["text"] for change in response.json()["changes"]]
        self.assertIn("department_has_member · loai: thuong → nhay_cam", texts)
        self.assertEqual(len(texts), 2)
        stored = (self.folder / "quan_he.csv").read_bytes()
        self.assertEqual(stored, csv_bytes(response.json()["relations"]))
        self.assertEqual(json.loads((self.folder / "policy.json").read_bytes())["version"], 2)
        for edit in ({"quan_he": "salary_band", "kieu_duoi": "x"}, {"quan_he": "khong_co", "loai": "thuong"},
                     {"quan_he": "salary_band", "loai": "bi_mat"}):
            self.assertEqual(self.put(version=2, relations=[edit]).status_code, 422, edit)

    def test_policy_change_is_same_site_only(self):
        response = self.admin.put("/api/gateway/admin/policy", json={"version": 1, "relations": []},
                                  headers={"origin": "https://evil.example"})
        self.assertEqual(response.status_code, 403)


class LegacyPolicyMerge(unittest.TestCase):
    """Before 23/12/2026 the policy kept one table per kind; the server merges them once into one table."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root)
        self.folder = self.root / "data" / "private" / "gateway_policy"
        full_mask = (HEADER + "has_skill,thuong,co,employee,skill,\n"
                     "salary_band,nhay_cam,khong,employee,salary_band,\n").encode("utf-8")
        self.old = {"nhay_cam": SMALL, "che_het": full_mask}
        for kind, content in self.old.items():
            (self.folder / kind).mkdir(parents=True)
            (self.folder / kind / "quan_he.csv").write_bytes(content)
        (self.folder / "policy.json").write_text(json.dumps({"version": 3, "added": {"nhay_cam": {"salary_band": 3}}}), encoding="utf-8")

    def test_old_tables_become_one_new_version_and_stay_on_disk(self):
        user = signed_in(app_for(self.root))
        admin = signed_in(TestClient(user.app), ADMIN)
        merged = (self.folder / "quan_he.csv").read_bytes()
        self.assertEqual(merged, (HEADER + "belongs_to_department,thuong,co,employee,department,\n"
                                  "department_has_member,thuong,co,department,employee,belongs_to_department\n"
                                  "has_skill,thuong,co,employee,skill,\n"
                                  "salary_band,nhay_cam,khong,employee,salary_band,\n").encode("utf-8"))
        meta = json.loads((self.folder / "policy.json").read_bytes())
        self.assertEqual((meta["version"], meta["added"], meta["updated_by"]), (4, {"salary_band": 3}, "gateway"))
        for kind, content in self.old.items():
            self.assertEqual((self.folder / kind / "quan_he.csv").read_bytes(), content)
        page = admin.get("/api/gateway/admin/policy").json()
        self.assertEqual((page["version"], len(page["relations"]), page["added"]), (4, 4, {"salary_band": 3}))
        line = [entry for entry in log_lines(self.root) if entry["action"] == "policy_change"]
        self.assertEqual([(entry["version_from"], entry["version_to"]) for entry in line], [(3, 4)])
        self.assertIn("Gộp chính sách của hai loại dữ liệu thành một bảng: 4 quan hệ.", line[0]["changes"])
        # Starting again does not merge twice.
        signed_in(app_for(self.root))
        self.assertEqual(json.loads((self.folder / "policy.json").read_bytes())["version"], 4)
        self.assertEqual(len([entry for entry in log_lines(self.root) if entry["action"] == "policy_change"]), 1)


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
        self.admin = signed_in(TestClient(self.user.app), ADMIN)

    def test_fix_is_refused_after_a_policy_change_and_a_new_audit_uses_the_new_policy(self):
        audit = upload(self.user, "nhay_cam", self.sets["nhay_cam"]).json()
        policy = self.admin.get("/api/gateway/admin/policy").json()
        self.assertEqual(self.admin.put("/api/gateway/admin/policy", json={"version": policy["version"], "relations": [
            {"quan_he": "born_in", "loai": "nhay_cam"}]}).status_code, 200)
        response = self.user.post(f"/api/gateway/runs/{audit['run_id']}/fix")
        self.assertEqual(response.status_code, 409)
        self.assertIn("phiên bản 1 sang 2", response.json()["detail"])
        again = upload(self.user, "nhay_cam", self.sets["nhay_cam"])
        self.assertEqual(again.status_code, 200)
        current = self.user.get("/api/gateway/policy/quan_he.csv").content
        self.assertIn(b"born_in,nhay_cam,", current)
        folder = self.root / "data" / "private" / "gateway_runs" / again.json()["run_id"]
        self.assertEqual((folder / "input" / "quan_he.csv").read_bytes(), current)
        self.assertEqual(json.loads((folder / "run.json").read_bytes())["policy_version"], 2)
        self.assertEqual(self.user.post(f"/api/gateway/runs/{again.json()['run_id']}/fix").status_code, 200)

    def test_exception_flow_from_request_to_marked_export(self):
        audit = upload(self.user, "nhay_cam", low_utility_draft()).json()
        run_id = audit["run_id"]
        base = f"/api/gateway/runs/{run_id}"
        self.assertEqual(self.user.post(f"{base}/exception", json={"reason": "Cần gửi gấp cho kiểm toán."}).status_code, 409)
        fixed = self.user.post(f"{base}/fix").json()
        self.assertEqual(fixed["result"], "Chưa đạt")
        self.assertEqual(self.user.get(f"{base}/export").status_code, 409)
        self.assertEqual(self.user.post(f"{base}/exception", json={"reason": "ngắn"}).status_code, 422)
        demo_name = demo_employee_names()[0]
        reason = f"Giải trình kết quả đã xem của {demo_name} cho đơn vị kiểm toán nội bộ."
        request = self.user.post(f"{base}/exception", json={"reason": reason})
        self.assertEqual(request.json()["status"], "pending")
        assert_no_demo_names(self, request)
        self.assertEqual(self.user.post(f"{base}/exception", json={"reason": reason}).status_code, 409)
        other = signed_in(TestClient(self.user.app), NV2)
        self.assertEqual(other.post(f"{base}/exception", json={"reason": reason}).status_code, 404)
        self.assertEqual(self.user.post(f"/api/gateway/admin/exceptions/{run_id}", json={"decision": "approve"}).status_code, 404)

        listed = self.admin.get("/api/gateway/admin/exceptions").json()
        self.assertEqual((listed["pending"], listed["exceptions"][0]["exception"]["reason"]),
                         (1, reason.replace(demo_name, "[đã ẩn họ tên]")))
        self.assertEqual(self.admin.get("/api/gateway/admin/summary").json()["exceptions_pending"], 1)
        rejected = self.admin.post(f"/api/gateway/admin/exceptions/{run_id}", json={"decision": "reject", "note": f"Bớt trường của {demo_name}."})
        self.assertEqual(rejected.json()["status"], "exception_rejected")
        self.assertEqual(self.user.get(f"{base}/export").status_code, 409)
        status = self.user.get(f"{base}/exception")
        assert_no_demo_names(self, status)
        self.assertEqual(status.json()["note"], "Bớt trường của [đã ẩn họ tên].")
        self.user.post(f"{base}/exception", json={"reason": reason + " Lần hai."})
        approved = self.admin.post(f"/api/gateway/admin/exceptions/{run_id}", json={"decision": "approve", "note": "Theo hợp đồng số 12."})
        self.assertEqual(approved.json()["status"], "exception_approved")
        self.assertEqual(self.admin.post(f"/api/gateway/admin/exceptions/{run_id}", json={"decision": "reject"}).status_code, 409)

        # The employee signed out while waiting: after signing in again the history shows the decision and the download.
        self.user.post("/api/gateway/logout")
        self.user = signed_in(TestClient(self.user.app))
        history = self.user.get("/api/gateway/runs")
        assert_no_demo_names(self, history)
        row = next(item for item in history.json()["runs"] if item["run_id"] == run_id)
        self.assertEqual((row["exception"]["status"], row["exception"]["note"]), ("approved", "Theo hợp đồng số 12."))
        self.assertEqual((row["can_export"], row["export_by_exception"], row["exports"]), (True, True, 0))
        self.assertEqual((row["fix"]["result"], row["policy_version"], row["policy_current_version"]), ("Chưa đạt", 1, 1))
        self.assertEqual(other.get("/api/gateway/runs").json()["runs"], [])

        export = self.user.get(f"{base}/export")
        self.assertEqual(export.status_code, 200)
        self.assertIn('filename="ban_nhap_da_sua_ngoai_le.tsv"', export.headers["content-disposition"])
        first, rest = export.content.split(b"\n", 1)
        self.assertTrue(first.decode("utf-8").startswith("# XUẤT THEO NGOẠI LỆ: bản này CHƯA ĐẠT"))
        self.assertEqual(rest, (self.root / "data/private/gateway_runs" / run_id / "ban_nhap_da_sua.tsv").read_bytes())
        actions = [line["action"] for line in log_lines(self.root) if line["run_id"] == run_id]
        self.assertEqual(actions, ["audit", "fix", "exception_request", "exception_reject", "exception_request",
                                   "exception_approve", "export"])
        again = self.user.get("/api/gateway/runs").json()["runs"][0]
        self.assertEqual((again["run_id"], again["exports"], again["can_export"]), (run_id, 1, True))
        self.assertEqual(self.user.get(f"{base}/export").status_code, 200)
        self.assertTrue([line for line in log_lines(self.root) if line["action"] == "export"][-1]["exception"])

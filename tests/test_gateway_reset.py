"""`python -m risk_engine.gateway_audit reset-demo`: archive runs, log and policy (never delete), recreate the policy."""
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import tempfile
import unittest

from risk_engine import export_gateway, gateway_audit
from tests.test_gateway_admin import ADMIN
from tests.test_gateway_api import NEEDS_DATA, SEED, app_for, signed_in

NOW = datetime(2026, 12, 12, 9, 30, 0, tzinfo=timezone.utc)


@NEEDS_DATA
class ResetDemo(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root)
        self.private = self.root / "data" / "private"
        for run_id in ("a" * 32, "b" * 32):
            folder = self.private / "gateway_runs" / run_id
            folder.mkdir(parents=True)
            (folder / "run.json").write_text(json.dumps({"run_id": run_id}), encoding="utf-8")
        (self.private / "gateway_log.jsonl").write_text('{"action": "login"}\n{"action": "audit"}\n{"action": "fix"}\n',
                                                         encoding="utf-8")
        policy = self.private / "gateway_policy"
        for kind in ("nhay_cam", "che_het"):
            (policy / kind).mkdir(parents=True)
            (policy / kind / "quan_he.csv").write_bytes(b"da sua\n")
        (policy / "policy.json").write_text(json.dumps({"version": 4, "full_mask_threshold": 0.05}), encoding="utf-8")
        self.before = {path.relative_to(self.private): path.read_bytes() for path in self.private.rglob("*") if path.is_file()}

    def test_moves_everything_into_the_archive_and_recreates_policy_version_one(self):
        result = gateway_audit.reset_demo(self.root, SEED, now=NOW)
        archive = self.private / "gateway_archive" / "20261212T093000Z"
        self.assertEqual(Path(result["archive"]), archive)
        self.assertEqual([item["from"] for item in result["moved"]], [
            "gateway_runs", "gateway_log.jsonl", "gateway_policy/policy.json",
            "gateway_policy/che_het/quan_he.csv", "gateway_policy/nhay_cam/quan_he.csv"])
        self.assertEqual([item["detail"] for item in result["moved"][:3]],
                         ["2 lần kiểm định", "3 dòng nhật ký", "phiên bản 4, ngưỡng 0.05"])
        # Nothing deleted: every old file is in the archive, byte for byte.
        for relative, content in self.before.items():
            self.assertEqual((archive / relative).read_bytes(), content, relative)
        self.assertEqual(json.loads((archive / "reset.json").read_bytes())["moved"], result["moved"])
        self.assertFalse((self.private / "gateway_runs").exists())
        self.assertFalse((self.private / "gateway_log.jsonl").exists())

        meta = json.loads((self.private / "gateway_policy" / "policy.json").read_bytes())
        self.assertEqual((meta["version"], meta["full_mask_threshold"]), (1, 0.09))
        self.assertEqual((self.private / "gateway_policy" / "nhay_cam" / "quan_he.csv").read_bytes(),
                         export_gateway.bundle(SEED, "nhay_cam", version="v3_3")["quan_he.csv"])
        self.assertEqual((self.private / "gateway_policy" / "che_het" / "quan_he.csv").read_bytes(),
                         export_gateway.bundle(SEED, "che_het")["quan_he.csv"])

        admin = signed_in(app_for(self.root), ADMIN)
        self.assertEqual((admin.get("/api/gateway/admin/policy").json()["version"],
                          admin.get("/api/gateway/admin/runs").json()["runs"]), (1, []))

    def test_second_reset_in_the_same_second_gets_its_own_folder(self):
        gateway_audit.reset_demo(self.root, SEED, now=NOW)
        again = gateway_audit.reset_demo(self.root, SEED, now=NOW)
        self.assertTrue(again["archive"].endswith("20261212T093000Z-2"))
        self.assertEqual([item["from"] for item in again["moved"]], [
            "gateway_policy/policy.json", "gateway_policy/che_het/quan_he.csv", "gateway_policy/nhay_cam/quan_he.csv"])
        self.assertEqual(again["moved"][0]["detail"], "phiên bản 1, ngưỡng 0.09")


if __name__ == "__main__":
    unittest.main()

"""Adding relations to an approved domain: overlap counts, the admin's choice, locked rows and reference labels."""
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from audit_demo.gateway_policy import DomainPolicy, PolicyStore, csv_bytes
from risk_engine.policy_draft import draft_messages, draft_policy
from risk_engine.policy_draft_prompt import PROMPT_VERSION, SUPPLEMENT, SUPPLEMENT_VERSION, SYSTEM
from risk_engine.policy_schema import inspect_schema
from tests.test_gateway_admin import ADMIN
from tests.test_gateway_api import NEEDS_DATA, SEED, app_for, signed_in
from tests.test_gateway_lp import POLICY_REQUEST, join_drafts, mock_client, submit

NAMES = ("Tên Giả Alpha", "Tên Giả Beta")
ORDINARY, SENSITIVE = "thuong", "nhay_cam"


def row(name, label, tail, person="employee"):
    return {"quan_he": name, "loai": label, "nguoi_ngoai_biet": "khong", "kieu_dau": person, "kieu_duoi": tail, "chieu_xuoi": ""}


def upload(labels):
    """Two people with every relation; sensitive facts are behind ANO_ in the draft."""
    original, draft = [], []
    for index, name in enumerate(NAMES, 1):
        for relation, label in labels.items():
            value = f"gia_tri_{relation}_{index}"
            original.append(f"{name}\t{relation}\t{value}\n")
            draft.append(f"{name if label == ORDINARY else f'ANO_0000{index}'}\t{relation}\t{value}\n")
    mapping = "".join(f"ANO_0000{index}\t{name}\n" for index, name in enumerate(NAMES, 1))
    return {"kg_goc.tsv": "".join(original).encode(), "ban_nhap.tsv": "".join(draft).encode(), "anh_xa.tsv": mapping.encode()}


HR = [row("age_band", ORDINARY, "age_band"), row("has_medical_condition", SENSITIVE, "medical_condition"),
      row("has_skill", ORDINARY, "skill")]
HOSPITAL = {"age_band": SENSITIVE, "has_medical_condition": SENSITIVE, "nam_nhap_vien": ORDINARY, "ma_bao_hiem": SENSITIVE}


class SupplementAPI(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.policy = PolicyStore(self.root / "data/private/gateway_policy")
        self.user = signed_in(app_for(self.root))
        self.admin = signed_in(TestClient(self.user.app), ADMIN)
        self.labels = {}  # what the mock provider answers; sensitive when not listed
        self.asked = []

        def answer(description, stats, *, only=None, **kwargs):
            names = sorted(only if only is not None else {stat["quan_he"] for stat in stats})
            self.asked.append(names)
            rows = [{"quan_he": name, "loai": self.labels.get(name, SENSITIVE), "kieu_dau": "nguoi_llm", "kieu_duoi": f"kieu_{name}",
                     "nguoi_ngoai_biet": "khong", "can_cu": "ten_quan_he", "chac_chan": "cao", "mo_ta_noi": "khong_nhac",
                     "trich_mo_ta": ""} for name in names]
            return draft_policy(description, stats, only=only, allow_mock=True, client_factory=lambda: mock_client(rows), **kwargs)

        draft = patch("audit_demo.gateway_requests.draft_policy", side_effect=answer)
        draft.start()
        self.addCleanup(draft.stop)
        self.addCleanup(join_drafts)

    def hr(self, rows=HR):
        """The one HR table, shared by both kinds of data."""
        folder = self.policy.folder
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "quan_he.csv").write_bytes(csv_bytes(rows))
        (folder / "policy.json").write_text(json.dumps({"version": 3, "full_mask_threshold": 0.06}), encoding="utf-8")

    def request(self, labels, status="cho_duyet"):
        response = submit(self.user, upload(labels))
        self.assertEqual(response.status_code, 202, response.text)
        join_drafts()
        endpoint = f"{POLICY_REQUEST}/{response.json()['request']['run_id']}"
        detail = self.admin.get(endpoint).json()
        self.assertEqual(detail["status"], status)
        return endpoint, detail

    def choose(self, endpoint, kind, name=None):
        response = self.admin.post(f"{endpoint}/choice", json={"kieu": kind, "mien": name})
        join_drafts()
        return response, self.admin.get(endpoint).json()

    def log(self, action):
        return [item for item in self.admin.get("/api/gateway/admin/log").json()["items"] if item["action"] == action]

    def test_one_overlapping_domain_is_drafted_as_a_supplement(self):
        self.hr()
        labels = {item["quan_he"]: item["loai"] for item in HR} | {"has_blood_type": SENSITIVE}
        endpoint, detail = self.request(labels)
        self.assertEqual(self.asked, [["has_blood_type"]])
        self.assertEqual(detail["overlaps"], [{"mien": "nhan_su", "policy_version": 3, "trung": 3, "tong": 4}])
        self.assertEqual(detail["choice"], {"kieu": "bo_sung", "mien": "nhan_su", "policy_version": 3, "tu_dong": True})
        self.assertEqual(detail["draft"]["meta"]["prompt_version"], SUPPLEMENT_VERSION)
        rows = {item["quan_he"]: item for item in detail["rows"]}
        self.assertEqual({name for name, item in rows.items() if item.get("khoa")}, {"age_band", "has_medical_condition", "has_skill"})
        self.assertFalse(any(item["flags"] for item in rows.values() if item.get("khoa")))
        # The people of the file already have a type in the approved rows, so the new row takes it.
        self.assertEqual((rows["has_blood_type"]["kieu_dau"], rows["has_blood_type"]["kieu_duoi"]), ("employee", "kieu_has_blood_type"))
        self.assertEqual(detail["flags"], [])

        for name, change in (("age_band", {"loai": SENSITIVE}), ("has_skill", {"kieu_duoi": "khac"})):
            locked = self.admin.put(f"{endpoint}/relations", json={"relations": [{"quan_he": name, **change}]})
            self.assertEqual(locked.status_code, 422)
            self.assertIn("bị khóa", locked.json()["detail"])
        self.assertEqual(self.admin.get(endpoint).json()["rows"], detail["rows"])
        self.assertEqual(self.admin.post(f"{endpoint}/approve", json={"mien": "mien_khac", "policy_version": 3}).status_code, 422)
        self.assertEqual(self.admin.post(f"{endpoint}/approve", json={"mien": "nhan_su"}).status_code, 409)
        self.assertEqual(self.admin.post(f"{endpoint}/approve", json={"mien": "nhan_su", "policy_version": 3}).status_code, 200)

        policy = self.policy.domain("nhan_su", "nhay_cam")
        self.assertEqual((policy.version, {name: policy.rows[name] for name in rows if rows[name].get("khoa")}),
                         (4, {item["quan_he"]: item for item in HR}))
        self.assertEqual(policy.rows["has_blood_type"]["loai"], SENSITIVE)
        # One table: the fully masked kind reads the same rows.
        self.assertEqual(self.policy.domain("nhan_su", "che_het").content, policy.content)
        self.assertEqual((self.policy.folder / "quan_he.csv").read_bytes(), policy.content)
        meta = json.loads((self.policy.folder / "policy.json").read_bytes())
        self.assertEqual((meta["full_mask_threshold"], meta["quan_he_sha256"]), (0.06, sha256(policy.content).hexdigest()))
        page = self.admin.get("/api/gateway/admin/policy").json()
        self.assertEqual(page["added"], {"has_blood_type": 4})
        self.assertEqual(page["history"][0]["changes"], ["Thêm quan hệ has_blood_type (nhay_cam)"])
        self.assertNotIn("added", self.user.get("/api/gateway/policy").json())
        approved = self.log("policy_approve")[0]
        self.assertEqual((approved["added"], approved["choice"]["kieu"], approved["overlaps"][0]["trung"]), (["has_blood_type"], "bo_sung", 3))
        again = submit(self.user, upload(labels))
        self.assertEqual((again.status_code, again.json()["mien"]), (200, "nhan_su"))
        self.assertNotEqual(again.json()["metrics"]["checks"]["relative_error"], "khong_ap_dung")

    def test_new_domain_shows_reference_labels_and_does_not_copy_them(self):
        self.hr()
        self.labels = {"nam_nhap_vien": ORDINARY}
        endpoint, detail = self.request(HOSPITAL)
        self.assertEqual((detail["overlaps"][0]["trung"], detail["reruns_remaining"]), (2, 2))
        response, detail = self.choose(endpoint, "mien_moi")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(self.asked, [["ma_bao_hiem", "nam_nhap_vien"], sorted(HOSPITAL)])
        self.assertEqual((detail["status"], detail["attempts"], detail["reruns_remaining"]), ("cho_duyet", 2, 1))
        self.assertEqual(detail["draft"]["meta"]["prompt_version"], PROMPT_VERSION)
        rows = {item["quan_he"]: item for item in detail["rows"]}
        self.assertEqual({name: item["nhan_tham_khao"] for name, item in rows.items() if item["nhan_tham_khao"]},
                         {"age_band": [{"mien": "nhan_su", "loai": ORDINARY}],
                          "has_medical_condition": [{"mien": "nhan_su", "loai": SENSITIVE}]})
        self.assertFalse(any(item.get("khoa") for item in rows.values()))
        self.assertEqual((rows["age_band"]["loai"], rows["age_band"]["kieu_dau"]), (SENSITIVE, "nguoi_llm"))
        self.assertEqual([name for name, item in rows.items() if "Khác miền Nhân sự" in item["flags"]], ["age_band"])
        for label, flagged in ((ORDINARY, False), (SENSITIVE, True)):
            edited = self.admin.put(f"{endpoint}/relations", json={"relations": [{"quan_he": "age_band", "loai": label}]}).json()
            self.assertEqual("Khác miền Nhân sự" in next(item["flags"] for item in edited["rows"] if item["quan_he"] == "age_band"), flagged)
        self.assertEqual(self.admin.post(f"{endpoint}/approve", json={"mien": "nhan_su"}).status_code, 422)
        self.assertEqual(self.admin.post(f"{endpoint}/approve", json={"mien": "benh_vien"}).status_code, 200)
        self.assertEqual(self.policy.domain("benh_vien", "nhay_cam").rows["age_band"]["loai"], SENSITIVE)
        self.assertEqual((self.policy.version(), self.policy.rows()), (3, HR))
        choice = self.log("policy_choice")[0]
        self.assertEqual((choice["choice"]["kieu"], choice["overlaps"][0]["mien"]), ("mien_moi", "nhan_su"))

    def test_switching_counts_towards_the_limit_and_then_leaves_the_table_to_the_admin(self):
        self.hr()
        endpoint, _ = self.request(HOSPITAL)
        self.admin.put(f"{endpoint}/relations", json={"relations": [{"quan_he": "ma_bao_hiem", "loai": ORDINARY}]})
        for attempt, (kind, name) in enumerate((("mien_moi", None), ("bo_sung", "nhan_su")), 2):
            response, detail = self.choose(endpoint, kind, name)
            self.assertEqual((response.status_code, detail["attempts"], len(self.asked)), (200, attempt, attempt))
        self.assertEqual({item["quan_he"]: item["loai"] for item in detail["rows"]}["ma_bao_hiem"], SENSITIVE)  # the old edit is gone
        self.assertEqual(self.choose(endpoint, "bo_sung", "nhan_su")[0].status_code, 409)
        self.assertEqual(self.admin.post(f"{endpoint}/draft").status_code, 409)
        response, detail = self.choose(endpoint, "mien_moi")
        self.assertEqual((response.status_code, detail["status"], detail["draft"], len(self.asked)), (200, "cho_duyet", None, 3))
        self.assertEqual({item["loai"] for item in detail["rows"]}, {SENSITIVE})

    def test_several_domains_wait_for_the_choice(self):
        self.hr()
        self.policy.publish(DomainPolicy("phong_kham", 1, None, csv_bytes([
            row("has_medical_condition", SENSITIVE, "benh", "nguoi"), row("ma_bao_hiem", SENSITIVE, "ma", "nguoi"),
            row("nam_nhap_vien", ORDINARY, "nam", "nguoi")]), "nguoi"), "admin", "seed")
        endpoint, detail = self.request(HOSPITAL, "cho_chon_mien")
        self.assertEqual((self.asked, detail["rows"], detail["choice"], detail["reruns_remaining"]), ([], [], None, 3))
        self.assertEqual([(item["mien"], item["trung"], item["tong"]) for item in detail["overlaps"]],
                         [("phong_kham", 3, 4), ("nhan_su", 2, 4)])
        listed = self.admin.get(POLICY_REQUEST).json()
        self.assertEqual((listed["pending"], listed["requests"][0]["choice"]), (1, None))
        mine = self.user.get("/api/gateway/runs")
        self.assertEqual(mine.json()["policy_requests"][0]["status"], "cho_chon_mien")
        for hidden in ("phong_kham", "overlaps", "trung", "choice"):
            self.assertNotIn(hidden, mine.text)
        for method, path, body in (("POST", "draft", None), ("PUT", "relations", {"relations": []}), ("POST", "approve", {"mien": "moi"})):
            self.assertEqual(self.admin.request(method, f"{endpoint}/{path}", json=body).status_code, 409)
        self.assertEqual(self.user.post(f"{endpoint}/choice", json={"kieu": "mien_moi"}).status_code, 404)
        self.assertEqual(self.choose(endpoint, "bo_sung", "khong_co")[0].status_code, 422)
        _, detail = self.choose(endpoint, "bo_sung", "phong_kham")
        self.assertEqual((detail["attempts"], self.asked), (1, [["age_band"]]))
        self.assertEqual(self.admin.post(f"{endpoint}/approve", json={"mien": "phong_kham", "policy_version": 1}).status_code, 200)
        page = self.admin.get("/api/gateway/admin/policy", params={"mien": "phong_kham"}).json()
        self.assertEqual((page["version"], page["added"]), (2, {"age_band": 2}))

    def test_locked_rows_follow_the_domain_until_approval(self):
        self.hr()
        endpoint, _ = self.request(HOSPITAL)
        self.policy.update(3, [{"quan_he": "age_band", "loai": SENSITIVE}], "admin")
        self.assertEqual(self.admin.post(f"{endpoint}/approve", json={"mien": "nhan_su", "policy_version": 3}).status_code, 409)
        detail = self.admin.get(endpoint).json()
        self.assertEqual((detail["choice"]["policy_version"], {item["quan_he"]: item["loai"] for item in detail["rows"]}["age_band"]),
                         (4, SENSITIVE))
        self.assertEqual(self.admin.post(f"{endpoint}/approve", json={"mien": "nhan_su", "policy_version": 4}).status_code, 200)
        self.assertEqual(self.policy.version(), 5)

    def test_no_overlap_keeps_the_new_domain_flow(self):
        self.hr()
        _, detail = self.request({"so_ho_so": ORDINARY, "ket_qua": SENSITIVE})
        self.assertEqual((detail["overlaps"], detail["choice"]["kieu"], self.asked), ([], "mien_moi", [["ket_qua", "so_ho_so"]]))

    def test_supplement_prompt_keeps_the_context_and_names_only_the_new_relations(self):
        inspection = inspect_schema(upload(HOSPITAL))
        messages = draft_messages("Hồ sơ.", inspection.stats, {"ma_bao_hiem"})
        self.assertEqual(messages[0]["content"], SYSTEM + SUPPLEMENT)
        context, _, asked = messages[1]["content"].partition("Quan he can soan nhap:")
        self.assertEqual(json.loads(asked), ["ma_bao_hiem"])
        self.assertTrue(all(name in context for name in HOSPITAL))
        self.assertFalse(any(hidden in messages[1]["content"] for hidden in (*NAMES, "ANO_0", "gia_tri_")))
        self.assertEqual(draft_messages("Hồ sơ.", inspection.stats)[0]["content"], SYSTEM)

    @NEEDS_DATA
    def test_demo_bundle_extends_hr_and_keeps_the_query_gate(self):
        from risk_engine.export_gateway import parse_relations
        from risk_engine.gateway_audit import init_policy
        from risk_engine.gateway_extra_demo import RELATION, build
        content = build(SEED)
        self.assertEqual(content, build(SEED))
        manifest = json.loads(content.pop("manifest.json"))
        self.assertEqual({name: sha256(data).hexdigest() for name, data in content.items()},
                         {name: info["sha256"] for name, info in manifest["files"].items()})
        init_policy(SEED, out=self.policy.folder)
        before = parse_relations((self.policy.folder / "quan_he.csv").read_bytes())
        files = {name: data for name, data in content.items() if name != "quan_he.csv"}
        identifier = submit(self.user, files).json()["request"]["run_id"]
        join_drafts()
        endpoint = f"{POLICY_REQUEST}/{identifier}"
        detail = self.admin.get(endpoint).json()
        self.assertEqual([(item["trung"], item["tong"]) for item in detail["overlaps"]], [(14, 15)])
        self.assertEqual((self.asked, detail["flags"]), ([[RELATION]], []))
        version = detail["choice"]["policy_version"]
        self.assertEqual(self.admin.post(f"{endpoint}/approve", json={"mien": "nhan_su", "policy_version": version}).status_code, 200)
        self.assertEqual(self.policy.version(), version + 1)
        self.assertEqual(self.policy.domain("nhan_su", "nhay_cam").rows[RELATION]["loai"],
                         parse_relations(content["quan_he.csv"])[RELATION]["loai"])
        after = parse_relations((self.policy.folder / "quan_he.csv").read_bytes())
        self.assertEqual(({name: after[name] for name in before}, set(after) - set(before)), (before, {RELATION}))
        first = self.user.get(f"/api/gateway/runs/{identifier}").json()["audit_result"]
        again = submit(self.user, files)
        self.assertEqual((again.status_code, again.json()["mien"]), (200, "nhan_su"))
        for result in (first, again.json()):
            self.assertEqual((result["result"], result["metrics"]["schema_flags"], result["metrics"]["median_relative_error"],
                              result["metrics"]["checks"]["relative_error"]), ("Chưa đạt", 1245, 0.25, False))
        fixed = self.user.post(f"/api/gateway/runs/{identifier}/fix").json()
        self.assertEqual((fixed["result"], fixed["metrics"]["checks"]["relative_error"]), ("Đạt", True))


if __name__ == "__main__":
    unittest.main()

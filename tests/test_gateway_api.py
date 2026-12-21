"""Gateway employee portal API: sign-in, audit of the demo sets, policy check, Fix, export and what never leaks."""
import json
from functools import lru_cache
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
from fb15k_demo.baselines import METHODS
from risk_engine import export_gateway, gateway_audit

SEED = 4242
HAS_DATA = all((folder / "manifest.json").is_file() for folder in (
    V3_1_OUTPUT / str(SEED), destination_for(SEED, "standard"), destination_for(SEED, "inverse")))
NEEDS_DATA = unittest.skipUnless(HAS_DATA, "Cần bộ dữ liệu công ty giả lập v3.1, v3.2 và v3.3 seed 4242 trên máy")
ENV = {"GATEWAY_SESSION_KEY": "k" * 40, "GATEWAY_PASSWORD_NV1": "mat-khau-lan", "GATEWAY_PASSWORD_NV2": "mat-khau-quan",
       "GATEWAY_PASSWORD_ADMIN": "mat-khau-hoa"}
NV1 = ("nv1", "mat-khau-lan")
NV2 = ("nv2", "mat-khau-quan")
LEAKS = re.compile(r"NV\d{4}|PUB_|SRC_|ANO_\d{5}\tNV")


@lru_cache(maxsize=1)
def demo_employee_names():
    source = json.loads((V3_1_OUTPUT / str(SEED) / "source.json").read_bytes())
    return [row["full_name"] for row in source["employees"]]


def assert_no_demo_names(test, response):
    text = response.text.casefold()
    test.assertFalse(any(name.casefold() in text for name in demo_employee_names()),
                     f"Protected name in {response.request.method} {response.request.url.path}")


def app_for(root: Path, *, env=ENV, **config_changes) -> TestClient:
    config = json.loads(CONFIG.read_bytes())
    for key, value in config_changes.items():
        config[key] = {**config[key], **value} if isinstance(value, dict) else value
    app = FastAPI()
    app.include_router(create_gateway_router(root, config=config, env=env))
    return TestClient(app)


def signed_in(client: TestClient, who=NV1) -> TestClient:
    response = client.post("/api/gateway/login", json={"email": who[0], "password": who[1]})
    assert response.status_code == 200, response.text
    return client


def log_text(root: Path) -> str:
    path = root / "data" / "private" / "gateway_log.jsonl"
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def upload(client: TestClient, kind: str, files: dict[str, bytes], send_policy: bool = False, *, filenames=None):
    """The employee sends three files; quan_he.csv comes from the approved policy on the server."""
    fields = [("ban_nhap", "ban_nhap.tsv"), ("kg_goc", "kg_goc.tsv"), ("anh_xa", "anh_xa.tsv")]
    if send_policy:
        fields.append(("quan_he", "quan_he.csv"))
    parts = {field: ((filenames or {}).get(field, name), files[name], "text/plain") for field, name in fields}
    return client.post("/api/gateway/audit", data={"kind": kind}, files=parts)


def full_fix(client, files):
    fields = {key: (key + ".tsv", files[key + ".tsv"]) for key in ("ban_nhap", "kg_cong_khai", "anh_xa")
              if key + ".tsv" in files}
    return client.post("/api/gateway/fix-full-mask", data={"kind": "che_het"}, files=fields)


def low_utility_draft():
    files = export_gateway.bundle(SEED, "nhay_cam", version="v3_3")
    facts = files["ban_nhap.tsv"].splitlines(keepends=True)
    files["ban_nhap.tsv"] = b"".join(facts[::4])
    return files


class FullMaskFix(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        policy = root / "data/private/gateway_policy/che_het"
        policy.mkdir(parents=True)
        shutil.copyfile(Path(gateway_audit.__file__).with_name("full_mask_relations.csv"), policy / "quan_he.csv")
        self.client = app_for(root, seed=789123)
        self.files = {"ban_nhap.tsv": b"ANO_00001\tjoined_year\tYEAR_2023\nANO_00001\thas_skill\tSKILL_A\n"}

    def test_fix_only_download_uses_local_catalog_and_keeps_unmatched_values(self):
        self.assertEqual(full_fix(self.client, self.files).status_code, 401)
        signed_in(self.client)
        fixed = full_fix(self.client, self.files)
        expected = b"ANO_00001\thas_skill\tSKILL_A\nANO_00001\tjoined_year\tYEAR_RANGE_2022_2024\n"
        self.assertEqual((fixed.status_code, fixed.content, fixed.headers["x-fix-changed"]), (200, expected, "1"))
        self.assertNotIn("x-fix-removed", fixed.headers)
        self.assertEqual(full_fix(self.client, self.files).content, expected)
        stable = full_fix(self.client, {**self.files, "ban_nhap.tsv": expected})
        self.assertEqual((stable.content, stable.headers["x-fix-changed"]), (expected, "0"))
        self.assertEqual(self.client.get("/api/gateway/runs").json()["total"], 0)

    def test_fix_rejects_private_identifiers_and_does_not_echo_them(self):
        signed_in(self.client)
        for value in ("Nguyen Minh An", "xNguyễn Minh Anx", "PUB_1234", "SRC_1234"):
            files = {"ban_nhap.tsv": f"ANO_00001\thas_skill\t{value}\n".encode(),
                     "anh_xa.tsv": "ANO_00001\tNguyễn Minh An\n".encode()}
            response = full_fix(self.client, files)
            self.assertEqual(response.status_code, 422)
            self.assertNotIn(value, response.text)

    def test_public_kg_filters_after_generalization_by_distinct_profile_count(self):
        signed_in(self.client)
        draft = self.files["ban_nhap.tsv"] + (
            b"SKILL_A\tskill_in_group\tGROUP_A\nANO_00001\thas_job_title\tTITLE_A\n"
            b"ANO_00001\tage_band\tAGE_A\nANO_00001\tsalary_band\tSAL_A\n")
        kg = (b"PUB_1\tx\tGROUP_A\nPUB_1\ty\tGROUP_A\nGROUP_A\tz\tPUB_2\n"
              b"PUB_1\tx\tYEAR_RANGE_2022_2024\nPUB_1\tx\tAGE_A\nPUB_2\tx\tAGE_A\nPUB_3\tx\tAGE_A\n"
              b"PUB_1\tx\tSAL_A\n")
        fixed = full_fix(self.client, {"ban_nhap.tsv": draft, "kg_cong_khai.tsv": kg})
        self.assertEqual((fixed.status_code, fixed.headers["x-fix-changed"], fixed.headers["x-fix-removed"]), (200, "2", "2"))
        self.assertEqual(set(fixed.content.splitlines()), {
            b"SKILL_A\tskill_in_group\tGROUP_A", b"ANO_00001\thas_job_title\tTITLE_A",
            b"ANO_00001\tage_band\tAGE_A", b"ANO_00001\tsalary_band\tSAL_A"})
        first = full_fix(self.client, {"ban_nhap.tsv": draft})
        second = full_fix(self.client, {"ban_nhap.tsv": first.content, "kg_cong_khai.tsv": kg})
        self.assertEqual((second.content, second.headers["x-fix-changed"], second.headers["x-fix-removed"]),
                         (fixed.content, "0", "2"))
        self.assertEqual(self.client.get("/api/gateway/runs").json()["total"], 0)
        none_removed = full_fix(self.client, {**self.files, "kg_cong_khai.tsv": b"PUB_1\tx\tOTHER\n"})
        self.assertEqual(none_removed.headers["x-fix-removed"], "0")

    def test_invalid_optional_kg_and_unmasked_person_positions_are_rejected(self):
        signed_in(self.client)
        for kg in (b"", b"PUB_1\tbad\n", b"A\tx\tB\n", b"PUB_1\tx\tANO_00001\n"):
            response = full_fix(self.client, {**self.files, "kg_cong_khai.tsv": kg})
            self.assertEqual(response.status_code, 422)
            self.assertNotIn("ANO_00001", response.text)
        for row in (b"Name\thas_skill\tSKILL_A\n", b"ANO_00001\treports_to\tName\n", b"ANO_wrong\thas_skill\tA\n"):
            self.assertEqual(full_fix(self.client, {"ban_nhap.tsv": row}).status_code, 422)


class Login(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root)
        self.client = app_for(self.root)

    def test_wrong_password_and_unknown_account_are_refused_the_same_way(self):
        for email, password in (("nv1", "sai"), ("ai.do@congty.test", "mat-khau-lan")):
            response = self.client.post("/api/gateway/login", json={"email": email, "password": password})
            self.assertEqual(response.status_code, 401)
            self.assertEqual(response.json()["detail"], "Sai tên đăng nhập hoặc mật khẩu.")
            self.assertNotIn(COOKIE, response.cookies)

    def test_login_sets_an_httponly_signed_cookie_and_me_returns_the_account(self):
        response = self.client.post("/api/gateway/login", json={"email": " NV1 ", "password": "mat-khau-lan"})
        self.assertEqual(response.json()["role"], "user")
        header = response.headers["set-cookie"]
        self.assertIn("HttpOnly", header)
        self.assertIn("SameSite=strict", header)
        self.assertNotIn("mat-khau", header)
        me = self.client.get("/api/gateway/me").json()
        self.assertEqual(me, {"email": "nv1", "name": "Nhân viên 1", "dept": "Phòng CNTT", "role": "user"})

    def test_second_employee_uses_the_configured_name(self):
        signed_in(self.client, NV2)
        self.assertEqual(self.client.get("/api/gateway/me").json(),
                         {"email": "nv2", "name": "Nhân viên 2", "dept": "Tài chính", "role": "user"})

    def test_admin_role_comes_from_server_config(self):
        signed_in(self.client, ("admin", "mat-khau-hoa"))
        self.assertEqual(self.client.get("/api/gateway/me").json(),
                         {"email": "admin", "name": "Admin", "dept": "Admin", "role": "admin"})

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
        self.assertEqual(self.client.get("/api/gateway/runs").status_code, 401)
        self.assertEqual(self.client.get(f"/api/gateway/runs/{'a' * 32}").status_code, 401)

    def test_missing_session_key_is_a_server_error_not_an_open_door(self):
        client = app_for(self.root, env={"GATEWAY_PASSWORD_NV1": "mat-khau-lan"})
        response = client.post("/api/gateway/login", json={"email": NV1[0], "password": NV1[1]})
        self.assertEqual(response.status_code, 503)

    def test_cross_site_post_is_refused(self):
        response = self.client.post("/api/gateway/login", json={"email": NV1[0], "password": NV1[1]},
                                    headers={"origin": "http://evil.test"})
        self.assertEqual(response.status_code, 403)


@NEEDS_DATA
class Audit(unittest.TestCase):
    filenames = {"ban_nhap": "bản nháp tháng 12.tsv", "anh_xa": "bảng đối chiếu.tsv", "kg_goc": "đồ thị nguồn.tsv"}

    @classmethod
    def setUpClass(cls):
        cls.root = Path(tempfile.mkdtemp())
        gateway_audit.init_policy(SEED, out=cls.root / "data" / "private" / "gateway_policy")
        cls.sets = {"nhay_cam": export_gateway.bundle(SEED, "nhay_cam", version="v3_3"),
                    "che_het": export_gateway.bundle(SEED, "che_het")}
        cls.client = signed_in(app_for(cls.root))
        cls.audits = {kind: upload(cls.client, kind, files, filenames=cls.filenames if kind == "nhay_cam" else None)
                      for kind, files in cls.sets.items() if kind == "nhay_cam"}
        cls.fixes = {kind: cls.client.post(f"/api/gateway/runs/{cls.audits[kind].json()['run_id']}/fix")
                     for kind in cls.audits}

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
        self.assertEqual(body["exposed_people"], [])

    def test_sensitive_facts_on_real_names_never_pass(self):
        """Adversarial drafts: nothing masked, one salary left on a name, and a name missing from the mapping file."""
        self.assertEqual(self.audits["nhay_cam"].json()["metrics"]["named_sensitive_facts"], 0)
        files = self.sets["nhay_cam"]
        mapping = dict(line.split("\t") for line in files["anh_xa.tsv"].decode().splitlines())
        rows = [line.split("\t") for line in files["ban_nhap.tsv"].decode().splitlines()]
        index = next(i for i, row in enumerate(rows) if row[1] == "salary_band")

        def draft(name):
            changed = [[name, *row[1:]] if i == index else row for i, row in enumerate(rows)]
            return "".join("\t".join(row) + "\n" for row in changed).encode()

        name = mapping[rows[index][0]]
        sensitive = sum(row[1] in {"salary_band", "has_medical_condition", "receives_treatment", "has_disability_status"}
                        for row in (line.split("\t") for line in files["kg_goc.tsv"].decode().splitlines()))
        for case, content, count in (("unmasked", files["kg_goc.tsv"], sensitive), ("one", draft(name), 1),
                                     ("unlisted", draft(name.upper()), 1)):
            with self.subTest(case=case):
                body = upload(self.client, "nhay_cam", {**files, "ban_nhap.tsv": content}).json()
                self.assertEqual((body["result"], body["metrics"]["named_sensitive_facts"]), ("Chưa đạt", count))
                self.assertIn("tên thật", body["reasons"][0])
                fixed = self.client.post(f"/api/gateway/runs/{body['run_id']}/fix").json()
                self.assertEqual((fixed["result"], fixed["metrics"]["named_sensitive_facts"]), ("Chưa đạt", count))
                self.assertEqual(self.client.get(f"/api/gateway/runs/{body['run_id']}/export").status_code, 409)
                asked = self.client.post(f"/api/gateway/runs/{body['run_id']}/exception", json={"reason": "Đối tác cần gấp."})
                self.assertEqual(asked.status_code, 409)
                self.assertIn("xuất lại bản nháp", asked.json()["detail"])

    def test_full_mask_direct_fix_and_download(self):
        self.assertEqual(upload(self.client, "che_het", self.sets["che_het"]).status_code, 422)
        before = self.client.get("/api/gateway/runs").json()
        response = full_fix(self.client, self.sets["che_het"])
        self.assertEqual(response.headers["cache-control"], "no-store")
        self.assertGreater(int(response.headers["x-fix-changed"]), 0)
        self.assertEqual(before, self.client.get("/api/gateway/runs").json())
        self.assertEqual(response.status_code, 200)
        self.assertIn('filename="ban_nhap_da_sua.tsv"', response.headers["content-disposition"])
        rows = [line.split("\t") for line in response.text.splitlines()]
        self.assertTrue(rows and all(len(row) == 3 for row in rows))
        self.assertIn("YEAR_RANGE_", response.text)
        relations = export_gateway.parse_relations(self.sets["che_het"]["quan_he.csv"])
        for head, relation, tail in rows:
            for key, column in ((head, "kieu_dau"), (tail, "kieu_duoi")):
                if relations[relation][column] == export_gateway.PERSON:
                    self.assertRegex(key, r"^ANO_[0-9]+$")
        self.assertIsNone(LEAKS.search(response.text))
        assert_no_demo_names(self, response)

    def test_named_export_matches_corpus_00(self):
        run_id = self.audits["nhay_cam"].json()["run_id"]
        response = self.client.get(f"/api/gateway/runs/{run_id}/export")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["cache-control"], "no-store")
        release = export_gateway.two_key_releases(SEED, ("00",))["00"]
        self.assertEqual(response.content, export_gateway.tsv_bytes(release["triples"]))
        names = {node["id"] for node in release["nodes"] if node["key_role"] == "identified"}
        self.assertEqual(len(names), 600)
        self.assertIsNone(LEAKS.search(response.text))

    def test_audit_only_names_people_identified_in_the_upload(self):
        for kind, response in self.audits.items():
            with self.subTest(kind=kind):
                body = response.json()
                mapping = dict(line.split("\t") for line in self.sets[kind]["anh_xa.tsv"].decode("utf-8").splitlines())
                people = body["exposed_people"]
                self.assertEqual(len(people), body["exposed_count"])
                self.assertEqual([person["name"] for person in people], [mapping[key] for key in body["exposed"]])
                self.assertTrue(any(person["shared_fields"] for person in people))
                ordinary = {key for key, row in export_gateway.parse_relations(self.sets[kind]["quan_he.csv"]).items()
                            if row["loai"] == export_gateway.ORDINARY}
                for person in people:
                    self.assertEqual(set(person), {"name", "shared_fields"})
                    self.assertLessEqual(set(person["shared_fields"]), ordinary)
                self.assertIsNone(LEAKS.search(response.text))
                self.assertEqual(response.headers["cache-control"], "no-store")

    def test_each_attack_method_has_its_rate_and_people(self):
        for response in (self.audits["nhay_cam"], self.fixes["nhay_cam"]):
            body = response.json()
            with self.subTest(stage=body["stage"]):
                mapping = dict(line.split("\t") for line in self.sets["nhay_cam"]["anh_xa.tsv"].decode("utf-8").splitlines())
                self.assertEqual(set(body["methods"]), set(METHODS))
                self.assertEqual(set(body["method_people"]), set(METHODS))
                for name, row in body["methods"].items():
                    people = body["method_people"][name]
                    self.assertEqual(set(row), {"hits", "rate", "wilson_95"})
                    self.assertEqual(len(people), row["hits"], name)
                    self.assertAlmostEqual(row["rate"], row["hits"] / body["metrics"]["subjects"])
                    self.assertLessEqual({person["name"] for person in people}, set(mapping.values()))
                self.assertEqual(body["method_people"][body["metrics"]["strongest"]], body["exposed_people"])
        run = json.loads((self.root / "data/private/gateway_runs" / body["run_id"] / "run.json").read_bytes())
        for stage in ("audit", "fix"):
            self.assertNotIn("method_people", run[stage])

    def test_audit_names_come_from_an_uploaded_mapping_outside_the_demo(self):
        files = dict(self.sets["nhay_cam"])
        mapping = dict(line.split("\t") for line in files["anh_xa.tsv"].decode("utf-8").splitlines())
        names = {name: f"Hồ sơ thử {number:03d}" for number, name in enumerate(sorted(mapping.values()), 1)}
        for field in ("ban_nhap.tsv", "kg_goc.tsv", "anh_xa.tsv"):
            rows = (line.split("\t") for line in files[field].decode("utf-8").splitlines())
            files[field] = export_gateway.tsv_bytes([tuple(names.get(value, value) for value in row) for row in rows])
        response = upload(self.client, "nhay_cam", files)
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body["exposed_people"])
        self.assertEqual([person["name"] for person in body["exposed_people"]],
                         [names[mapping[key]] for key in body["exposed"]])
        assert_no_demo_names(self, response)

    def test_other_employee_responses_do_not_carry_names_codes_or_mapping_rows(self):
        self.assertEqual(len(demo_employee_names()), 600)
        client = app_for(self.root)
        login = client.post("/api/gateway/login", json={"email": NV1[0], "password": NV1[1]})
        policy = "/api/gateway/policy"
        responses = [login, client.get("/api/gateway/me"),
                     client.get(policy), *(client.get(f"{policy}/{kind}/quan_he.csv") for kind in self.sets)]
        for audit_response in self.audits.values():
            audit = audit_response.json()
            run_id = audit["run_id"]
            run = f"/api/gateway/runs/{run_id}"
            responses.extend((client.get(f"{run}/exception"),
                              client.post(f"{run}/exception", json={"reason": "Cần gửi cho đối tác"}),
                              client.get(f"/api/gateway/admin/runs/{run_id}/people/{audit['exposed'][0]}")))
        responses.append(client.post("/api/gateway/logout"))
        for response in responses:
            self.assertIsNone(LEAKS.search(response.text))
            assert_no_demo_names(self, response)
        for response in (*self.audits.values(), *self.fixes.values()):
            self.assertNotIn("anh_xa", json.dumps(response.json()["metrics"]))

    def test_history_lists_own_runs_and_reopens_them_without_names(self):
        history = self.client.get("/api/gateway/runs")
        self.assertEqual(history.headers["cache-control"], "no-store")
        rows = {row["run_id"]: row for row in history.json()["runs"]}
        for kind in self.audits:
            audit, fixed = self.audits[kind].json(), self.fixes[kind].json()
            with self.subTest(kind=kind):
                row = rows[audit["run_id"]]
                self.assertEqual((row["kind"], row["audit"]["result"], row["fix"]["result"]), (kind, audit["result"], "Đạt"))
                self.assertEqual((row["can_fix"], row["can_export"], row["export_by_exception"]), (False, True, False))
                self.assertIsNone(row["exception"])
                detail = self.client.get(f"/api/gateway/runs/{audit['run_id']}")
                self.assertEqual(detail.headers["cache-control"], "no-store")
                body = detail.json()
                self.assertEqual(body["uploaded_files"], {
                    field: {"name": self.filenames[field] if kind == "nhay_cam" else f"{field}.tsv",
                            "bytes": len(self.sets[kind][f"{field}.tsv"])}
                    for field in ("ban_nhap", "anh_xa", "kg_goc")
                })
                # The reopened run gives back the same verdicts, without the names of the people guessed right.
                self.assertEqual(body["audit_result"], {key: value for key, value in audit.items() if key not in ("exposed_people", "method_people")})
                self.assertEqual(body["fix_result"], {key: value for key, value in fixed.items() if key not in ("exposed_people", "method_people")})
                self.assertNotIn("exposed_people", detail.text)
                self.assertNotIn("method_people", detail.text)
                self.assertEqual(body["audit_result"]["methods"]["ppr_pagerank"]["hits"], 61)
                for field in ("ban_nhap", "anh_xa", "kg_goc"):
                    content = self.client.get(f"/api/gateway/runs/{audit['run_id']}/files/{field}")
                    self.assertEqual(content.status_code, 200)
                    self.assertEqual(content.headers["cache-control"], "no-store")
                    self.assertEqual(content.headers["x-content-type-options"], "nosniff")
                    self.assertEqual(content.content, self.sets[kind][f"{field}.tsv"])
                    logged = json.loads(log_text(self.root).splitlines()[-1])
                    self.assertEqual((logged["action"], logged["account"], logged["run_id"], logged["file"]),
                                     ("view_file", NV1[0], audit["run_id"], f"{field}.tsv"))
                self.assertEqual(self.client.get(f"/api/gateway/runs/{audit['run_id']}/files/quan_he").status_code, 404)
                for response in (history, detail):
                    self.assertIsNone(LEAKS.search(response.text))
                    assert_no_demo_names(self, response)
        other = signed_in(app_for(self.root), NV2)
        self.assertFalse(set(rows) & {row["run_id"] for row in other.get("/api/gateway/runs").json()["runs"]})
        self.assertEqual(other.get(f"/api/gateway/runs/{self.audits['nhay_cam'].json()['run_id']}").status_code, 404)
        for outsider in (other, signed_in(app_for(self.root), ("admin", ENV["GATEWAY_PASSWORD_ADMIN"]))):
            self.assertEqual(outsider.get(f"/api/gateway/runs/{self.audits['nhay_cam'].json()['run_id']}/files/anh_xa").status_code, 404)
        self.assertEqual(self.client.get("/api/gateway/runs/" + "0" * 32).status_code, 404)

    def test_validation_errors_do_not_echo_employee_names(self):
        name = demo_employee_names()[0]
        invalid = dict(self.sets["nhay_cam"])
        invalid["ban_nhap.tsv"] += f"ANO_00001\t{name}\tSKILL_X\n".encode("utf-8")
        malformed = upload(self.client, "nhay_cam", invalid)
        self.assertEqual(malformed.status_code, 422)
        assert_no_demo_names(self, malformed)
        bad_login = self.client.post("/api/gateway/login", json={"email": name, "password": "", "extra": name})
        self.assertEqual(bad_login.status_code, 422)
        assert_no_demo_names(self, bad_login)

    def test_full_mask_rejects_an_employee_name_in_a_value(self):
        name = demo_employee_names()[0]
        invalid = dict(self.sets["che_het"])
        invalid["ban_nhap.tsv"] += f"ANO_00001\thas_skill\tKỹ năng {name}\n".encode("utf-8")
        response = full_fix(self.client, invalid)
        self.assertEqual(response.status_code, 422)
        self.assertIn("còn họ tên trong giá trị ở dòng", response.json()["detail"])
        assert_no_demo_names(self, response)

    def test_names_from_the_mapping_are_found_in_values_however_they_are_written(self):
        import unicodedata
        full, two = self.sets["che_het"], self.sets["nhay_cam"]
        names = [line.split("\t")[1] for line in full["anh_xa.tsv"].decode().splitlines()]
        suffixed = next(name for name in names if name.endswith(")"))
        bare = suffixed.rsplit(" (", 1)[0]
        plain = "".join(c for c in unicodedata.normalize("NFD", bare) if not unicodedata.combining(c)).replace("đ", "d").replace("Đ", "D")
        line = len(full["ban_nhap.tsv"].splitlines()) + 1
        for value in (suffixed, bare, bare.upper(), plain.lower(), bare.replace(" ", "   "), f"Kỹ năng {plain}"):
            with self.subTest(value=value):
                response = full_fix(self.client, {**full, "ban_nhap.tsv": full["ban_nhap.tsv"]
                                                           + f"ANO_00001\thas_skill\t{value}\n".encode()})
                self.assertEqual(response.status_code, 422)
                # An exact key is refused earlier, as a person outside an ANO_ position.
                exact = value in names
                self.assertEqual(response.json()["error"], "format" if exact else "names")
                self.assertIn(f"dòng {line}, quan hệ has_skill" if exact else f"dòng {line} (has_skill)", response.json()["detail"])
                self.assertNotIn(plain.lower(), unicodedata.normalize("NFD", response.text).lower())
                self.assertNotIn(bare.lower(), response.text.lower())
                log = log_text(self.root).lower()
                self.assertFalse(bare.lower() in log or plain.lower() in log)
        # One word of a name, or an abbreviation, is not a full name.
        for value in (bare.split()[-1], "".join(word[0] for word in bare.split())):
            self.assertEqual(full_fix(self.client, {**full, "ban_nhap.tsv": full["ban_nhap.tsv"]
                                    + f"ANO_00001\thas_skill\t{value}\n".encode()}).status_code, 200)
        response = upload(self.client, "nhay_cam", {**two, "ban_nhap.tsv": two["ban_nhap.tsv"]
                                                    + f"ANO_00001\thas_medical_condition\tBệnh của {plain}\n".encode()})
        self.assertEqual((response.status_code, response.json()["error"]), (422, "names"))

    def test_demo_sets_are_not_refused_by_the_name_check(self):
        for seed in (4242, 7):
            for kind, version in (("nhay_cam", "v3_3"), ("nhay_cam", "v3_2"), ("che_het", "v3_3")):
                with self.subTest(seed=seed, kind=kind, version=version):
                    files = export_gateway.bundle(seed, kind, version=version)
                    inputs = export_gateway.parse_inputs(files, kind, seed=seed, corpus="15", two_key=version)
                    self.assertEqual(gateway_audit.name_lines(files["ban_nhap.tsv"], inputs), [])

    def test_export_is_blocked_before_fix(self):
        response = upload(self.client, "nhay_cam", self.sets["nhay_cam"])
        export = self.client.get(f"/api/gateway/runs/{response.json()['run_id']}/export")
        self.assertEqual(export.status_code, 409)

    def test_another_account_cannot_fix_or_download_the_run(self):
        run_id = self.audits["nhay_cam"].json()["run_id"]
        other = signed_in(app_for(self.root), NV2)
        self.assertEqual(other.post(f"/api/gateway/runs/{run_id}/fix").status_code, 404)
        self.assertEqual(other.get(f"/api/gateway/runs/{run_id}/export").status_code, 404)
        self.assertEqual(other.get("/api/gateway/runs/../export").status_code, 404)

    def test_relation_policy_is_never_uploaded_the_approved_one_is_used(self):
        files = dict(self.sets["nhay_cam"])
        files["quan_he.csv"] = files["quan_he.csv"].replace(b"salary_band,nhay_cam,", b"salary_band,thuong,")
        for content in (files["quan_he.csv"], self.sets["nhay_cam"]["quan_he.csv"]):
            response = upload(self.client, "nhay_cam", {**files, "quan_he.csv": content}, send_policy=True)
            self.assertEqual(response.status_code, 422)
            self.assertIn("chính sách quan hệ hiện hành", response.json()["detail"])
        approved = (self.root / "data" / "private" / "gateway_policy" / "nhay_cam" / "quan_he.csv").read_bytes()
        stored = self.root / "data" / "private" / "gateway_runs" / self.audits["nhay_cam"].json()["run_id"] / "input"
        self.assertEqual(sorted(path.name for path in stored.iterdir()),
                         ["anh_xa.tsv", "ban_nhap.tsv", "kg_goc.tsv", "quan_he.csv"])
        self.assertEqual((stored / "quan_he.csv").read_bytes(), approved)

    def test_wrong_kind_and_bad_rows_are_explained(self):
        response = full_fix(self.client, self.sets["nhay_cam"])
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["error"], "format")
        files = dict(self.sets["che_het"])
        files["ban_nhap.tsv"] += b"ANO_00001\thas_skill\n"
        response = full_fix(self.client, files)
        self.assertEqual((response.status_code, response.json()["error"]), (422, "format"))
        self.assertIn("3 cột", response.json()["detail"])

    def test_oversized_file_is_refused(self):
        client = signed_in(app_for(self.root, limits={"file_bytes": 1000}))
        response = full_fix(client, self.sets["che_het"])
        self.assertEqual(response.status_code, 413)
        self.assertIn("ban_nhap.tsv", response.json()["detail"])


if __name__ == "__main__":
    unittest.main()

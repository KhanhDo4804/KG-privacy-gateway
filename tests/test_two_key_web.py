import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from audit_demo.app import create_app
from audit_demo.offline_auditoring import read_current_audit
from audit_demo.service import AuditService
from audit_demo.two_key_public import PUBLIC_RELATIVE
from fb15k_demo.baselines import METHODS
from risk_engine.experiment import write_json
from risk_engine.two_key_auditoring import _audit_repaired_graph
from risk_engine.two_key_mitigation import digest
from risk_engine.two_key_policy import quarantine_misfiled_edges


class TwoKeyWebTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        public = root / PUBLIC_RELATIVE
        graph = {"nodes": [{"id": key, "label": key, "type": "skill" if role == "value" else "employee", "key_role": role}
                           for key, role in (("ANO_00001", "masked"), ("Tên mô phỏng", "identified"), ("SKILL_01", "value"))],
                 "triples": [["ANO_00001", "has_skill", "SKILL_01"], ["Tên mô phỏng", "has_skill", "SKILL_01"]]}
        entry = {"employees": 1, "variant": "standard", "seed": 7, "manifest_sha256": "input", "plan_sha256": "plan",
                 "corpora": {"15": {"sha256": digest(graph), "nodes": 3, "edges": 2}}, "public_hashes": {}}
        write_json(public / "catalog.json", {"datasets": {"7": entry}, "labels": {"has_skill": "regular"},
                                             "methods": [], "paper": {}, "gate_thresholds": {}})
        write_json(public / "7/release/15.json", graph)
        metric = {"subjects": 1, "violations": 1, "violation_rate": 1, "methods": {}}
        write_json(public / "7/metrics/15.json", {"cells": {"none": metric}, "proposals": {}, "rankings": {}})
        write_json(root / "data/private/company_v3_2/7/evaluation/identities.json", {"ground_truth": "NEVER SERVE"})
        self.client = TestClient(create_app(AuditService(root)))
        self.addCleanup(self.client.close)
        self.steward = {"X-Mach-Role": "steward"}

    def post(self, fragment, revision, **fields):
        return self.client.post(f"/api/two-key/{fragment}", headers=self.steward, json={"revision": revision, **fields})

    def test_walkthrough_counts_public_members_without_modifying_project(self):
        public = Path(self.temp.name) / PUBLIC_RELATIVE
        catalog = {"datasets": {"4242": {"employees": 1, "corpora": {}}},
                   "labels": {"salary_band": "sensitive"}, "gate_thresholds": {}}
        for corpus, member in (("00", "Person"), ("15", "ANO_1")):
            graph = {"nodes": [{"id": "Person", "key_role": "identified"},
                               {"id": "ANO_1", "key_role": "masked"}],
                     "triples": [[member, "works_on_project", "PROJ_01"],
                                 ["ANO_1", "salary_band", "HIDDEN_VALUE"]]}
            catalog["datasets"]["4242"]["corpora"][corpus] = {"sha256": digest(graph)}
            write_json(public / "4242/release" / f"{corpus}.json", graph)
        write_json(public / "catalog.json", catalog)
        cell = {"violations": 1, "utility": {"retained_ordinary_fraction": 1, "median_relative_error": 0},
                "gate": {"checks": {"approval": False, "strict": True}}}
        write_json(public / "4242/metrics/15.json", {"cells": {"none": cell}, "proposals": {
            key: {"after": {"none": cell}} for key in ("A", "B")}})
        response = self.client.get("/api/two-key/walkthrough", headers=self.steward)
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["overview"], {"seed": 4242, "nodes": 2, "triples": 2,
                                            "scope": {"regular": [], "sensitive": ["salary_band"]}})
        self.assertEqual(body["counts"], {"00": {"named": 1, "masked": 0}, "15": {"named": 0, "masked": 1}})
        self.assertEqual(body["example"], {"key": "ANO_1", "sensitive_relations": ["salary_band"]})
        self.assertNotIn("HIDDEN_VALUE", response.text)
        self.assertNotIn("Person", response.text)
        self.assertTrue(body["results"]["A"]["technical"])
        self.assertEqual(self.client.get("/api/two-key/audit-log", headers=self.steward).json()["events"], [])

    def test_over_masking_compares_the_same_masked_key_from_published_corpora(self):
        public = Path(self.temp.name) / PUBLIC_RELATIVE
        corpora = {}
        nodes = [{"id": key, "label": key, "type": kind, "key_role": role} for key, kind, role in (
            ("Người thử", "employee", "identified"), ("ANO_00001", "employee", "masked"),
            ("Ứng viên A", "employee", "identified"),
            ("SKILL_01", "skill", "value"), ("SALARY_BAND_01", "salary_band", "value"),
        )]
        for corpus, ordinary_head in (("00", "Người thử"), ("05", "ANO_00001")):
            graph = {"nodes": nodes, "triples": [["ANO_00001", "salary_band", "SALARY_BAND_01"],
                                                 [ordinary_head, "has_skill", "SKILL_01"],
                                                 ["Ứng viên A", "has_skill", "SKILL_01"]]}
            corpora[corpus] = {"sha256": digest(graph)}
            write_json(public / f"4242/release/{corpus}.json", graph)
        public_graph = {
            "nodes": [
                {"id": "PUB_00009", "label": "Hồ sơ công khai", "type": "public_person", "key_role": "identified"},
                nodes[-2],
                {"id": "SCHOOL_01", "label": "Trường A", "type": "university", "key_role": "value"},
            ],
            "triples": [["PUB_00009", "has_skill", "SKILL_01"], ["PUB_00009", "graduated_from", "SCHOOL_01"]],
        }
        write_json(public / "4242/public_web/mid.json", public_graph)
        write_json(public / "catalog.json", {"datasets": {"4242": {"corpora": corpora,
                                                                   "public_hashes": {"mid": digest(public_graph)}}},
                                             "labels": {"has_skill": "regular", "salary_band": "sensitive"}})

        path = "/api/two-key/over-masking"
        response = self.client.get(path, headers=self.steward)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["cache-control"], "no-store")
        body = response.json()
        self.assertEqual(body["baseline_sha256"], corpora["00"]["sha256"])
        self.assertEqual(body["overview"]["moved_by_relation"], {"has_skill": 1})
        self.assertEqual(body["overview"]["moved_triples"], 1)
        self.assertEqual(body["overview"]["triples"], 3)
        sample, = body["cases"]
        self.assertEqual(sample["before"]["focus"], sample["after"]["focus"])
        before = sample["before"]["graph"]
        self.assertEqual([edge["relation"] for edge in before["edges"] if edge["source"] == sample["focus"]], ["salary_band"])
        self.assertEqual([edge["relation"] for edge in sample["after"]["graph"]["edges"] if edge["misfiled"]], ["has_skill"])
        shared_ids = {edge["id"] for edge in sample["after"]["graph"]["edges"] if not edge["misfiled"]}
        self.assertEqual({edge["id"] for edge in before["edges"]}, shared_ids)
        self.assertIn(("Ứng viên A", "candidate"), {(node["id"], node["role"]) for node in before["nodes"]})
        self.assertIn(("PUB_00009", "public"), {(node["id"], node["role"]) for node in before["nodes"]})
        self.assertIn(("graduated_from", "SCHOOL_01"), {(edge["relation"], edge["target"]) for edge in before["edges"]
                                                         if edge["side"] == "public"})
        self.assertNotIn("Người thử", response.text)
        self.assertEqual(self.client.get(path, params={"corpus": "00"}, headers=self.steward).status_code, 422)
        self.assertEqual(self.client.get(path, params={"corpus": "fix1"}, headers=self.steward).status_code, 422)
        self.assertEqual(self.client.get(path, headers={"X-Mach-Role": "partner"}).status_code, 403)

    def test_public_view_shows_schema_flags_but_no_private_witnesses(self):
        self.assertEqual(self.post("configure", 0, dataset="7", purpose="Kiểm thử", recipient="Đối tác").status_code, 200)
        self.assertEqual(self.post("policy", 1).status_code, 200)
        self.assertEqual(self.post("build", 2, corpus="15", level="L3").status_code, 422)
        self.assertEqual(self.post("build", 2, corpus="15").status_code, 200)
        graph = self.client.get("/api/two-key/graph").json()
        self.assertEqual(graph["schema_flags"], 1)
        self.assertEqual(sum(edge["misfiled"] for edge in graph["graph"]["edges"]), 1)
        summary = self.client.get("/api/two-key/assessment").json()
        self.assertEqual(summary["metrics"]["violations"], 1)
        self.assertNotIn("witnesses", str(summary))
        self.assertNotIn("ground_truth", str(graph))
        for path in ("/api/two-key/identities", "/api/two-key/move_events", "/api/two-key/merge",
                     "/data/private/company_v3_2/7/evaluation/identities.json"):
            self.assertEqual(self.client.get(path).status_code, 404)

    def test_auditoring_runs_all_three_corpora_and_returns_only_aggregate_counts(self):
        public = Path(self.temp.name) / PUBLIC_RELATIVE
        corpora = ("05", "10", "15")
        graph = {
            "nodes": [{"id": key, "key_role": role, "type": kind} for key, role, kind in (
                ("ANO_00001", "masked", "employee"), ("Tên ứng viên", "identified", "employee"),
                ("SKILL_01", "value", "skill"),
            )],
            "triples": [["ANO_00001", "has_skill", "SKILL_01"], ["Tên ứng viên", "has_skill", "SKILL_01"]],
        }
        entries = {corpus: {"sha256": digest(graph)} for corpus in corpora}
        write_json(public / "catalog.json", {"datasets": {"4242": {"corpora": entries}}})
        answers = {method: int(method not in ("weighted_anchor", "relation_path")) for method in METHODS}
        methods = {method: {"hits": n, "answered": n, "witness": "private fixture"} for method, n in answers.items()}
        metrics = {"cells": {"none": {"subjects": 1, "methods": methods}}}
        for corpus in corpora:
            write_json(public / f"4242/release/{corpus}.json", graph)
            write_json(public / f"4242/metrics/{corpus}.json", metrics)
        path = "/api/two-key/auditoring"
        response = self.client.post(path, headers=self.steward)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["cache-control"], "no-store")
        self.assertEqual(response.json(), {"seed": 4242, "corpora": [
            {"corpus": corpus, "subjects": 1, "graph_sha256": entries[corpus]["sha256"],
             "methods": {method: {"hits": n, "rho": float(n)} for method, n in answers.items()}}
            for corpus in corpora
        ]})
        self.assertEqual(self.client.post(path, headers={"X-Mach-Role": "partner"}).status_code, 403)
        methods["ppr_pagerank"] = {"hits": 0, "answered": 0}
        write_json(public / "4242/metrics/15.json", metrics)
        self.assertEqual(self.client.post(path, headers=self.steward).status_code, 503)

    def test_auditoring_embeds_confirmed_findings_only_in_the_offline_page(self):
        root = Path(self.temp.name)
        public = root / PUBLIC_RELATIVE
        offline = root / "data/private/risk_v3_2/auditoring/standard/4242"
        build = root / "web"
        build.mkdir()
        (build / "index.html").write_text("<html><head></head><body></body></html>", encoding="utf-8")
        name = "Nhân viên kiểm thử </script><script>"
        graph = {
            "nodes": [{"id": "ANO_00001", "label": "Khóa ẩn"}, {"id": name, "label": name},
                      {"id": "PROJECT_01", "label": "Dự án kiểm thử"}],
            "triples": [["ANO_00001", "works_on_project", "PROJECT_01"],
                        [name, "leads_project", "PROJECT_01"]],
        }
        digest_15 = digest(graph)
        corpora = {"10": {"sha256": "b" * 64}, "15": {"sha256": digest_15}}
        write_json(public / "catalog.json", {"datasets": {"4242": {"corpora": corpora}},
                                             "labels": {"works_on_project": "regular", "leads_project": "regular"}})
        write_json(public / "4242/release/15.json", graph)
        methods = {method: {"hits": int(method == "ppr_pagerank")} for method in METHODS}
        report = {
            "schema": "gateway.auditoring.identities.v1", "seed": 4242, "corpus": "15", "subjects": 1,
            "graph_sha256": digest_15,
            "rows": [{"masked_key": "ANO_00001", "identified_key": name,
                      "methods": ["ppr_pagerank"], "source_id": "DO NOT SERVE"}],
        }
        write_json(public / "4242/metrics/15.json", {"cells": {"none": {"subjects": 1, "methods": methods}}})
        write_json(public / "4242/metrics/10.json", {"cells": {"none": {"subjects": 1, "methods": methods}}})
        write_json(offline / "15.json", report)
        write_json(offline / "10.json", {**report, "corpus": "10"})

        app = create_app(AuditService(root), web_dir=build)
        path = "/company?view=auditoring"
        with TestClient(app) as client:
            self.assertNotIn("offline-auditoring-reports", client.get(path).text)
            app.state.offline_auditoring = True
            self.assertNotIn("offline-auditoring-reports", client.get("/company").text)
            response = client.get(path)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.headers["cache-control"], "private, no-store")
            self.assertNotIn(name, response.text)
            self.assertNotIn("DO NOT SERVE", response.text)
            data = json.loads(re.search(r'id="offline-auditoring-reports">(.*?)</script>', response.text).group(1))
            self.assertEqual(data["summary"], {"seed": 4242, "corpora": [
                {"corpus": corpus, "graph_sha256": corpus_entry["sha256"], "subjects": 1,
                 "methods": {method: {"hits": value["hits"], "rho": float(value["hits"])}
                             for method, value in methods.items()}}
                for corpus, corpus_entry in corpora.items()
            ]})
            self.assertEqual(data["reports"], {"15": {
                "graph_sha256": digest_15, "subjects": 1, "rows": [
                    {"masked_key": "ANO_00001", "identified_key": name, "methods": ["ppr_pagerank"],
                     "shared_anchors": [{"label": "Dự án kiểm thử", "relation": "works_on_project", "misfiled": True}]},
                ],
            }})
            self.assertEqual(client.get(path, headers={"Sec-Fetch-Site": "cross-site"}).status_code, 403)
            self.assertEqual(client.get(path, headers={"X-Forwarded-For": "192.0.2.1"}).status_code, 403)
        with TestClient(app, client=("192.0.2.1", 50200)) as client:
            self.assertEqual(client.get(path).status_code, 403)

    def test_auditoring_fix_saves_working_release_and_audit_runs_separately(self):
        root = Path(self.temp.name)
        public = root / PUBLIC_RELATIVE
        graph = {"nodes": [{"id": "ANO_00001", "label": "Khóa ẩn"}], "triples": []}
        corpora = ("05", "10", "15")
        releases = {corpus: {"sha256": corpus * 32} for corpus in corpora}
        catalog = {"datasets": {"4242": {"corpora": releases}}}
        write_json(public / "catalog.json", catalog)
        working_corpora = {corpus: {
            "graph": graph, "graph_sha256": digest(graph), "parent_sha256": releases[corpus]["sha256"],
            "quarantined": [], "unclassified_relations": [],
        } for corpus in corpora}
        results = {corpus: {
            "schema": "gateway.auditoring.identities.v1", "seed": 4242, "corpus": corpus,
            "graph_sha256": digest(graph), "subjects": 1,
            "methods": {method: {"hits": None, "signals": 0} for method in METHODS}, "rows": [],
        } for corpus in corpora}
        working = {"schema": "gateway.auditoring.working-release.v1", "seed": 4242,
                   "policy_sha256": digest({}), "corpora": working_corpora}
        report = {"schema": "gateway.auditoring.working-audit.v1", "seed": 4242,
                  "release_sha256": digest(working), "corpora": results}
        folder = root / "data/private/risk_v3_2/auditoring/standard/4242"

        def run_worker(project_root, operation):
            self.assertEqual(project_root, root)
            if operation == "audit-fix":
                write_json(folder / "working_release.json", working)
            elif operation == "audit-current":
                write_json(folder / "working_audit.json", report)
            else:
                self.fail(f"Unexpected offline operation: {operation}")

        path = "/api/two-key/auditoring"
        apply_path = "/api/two-key/over-masking/apply"
        with patch("audit_demo.two_key.run_auditoring_worker", side_effect=run_worker) as worker:
            self.assertEqual(self.client.post(path + "/fix", headers=self.steward).status_code, 403)
            self.assertEqual(self.client.post(apply_path, params={"corpus": "15"}, headers=self.steward).status_code, 403)
            self.client.app.state.offline_auditoring = True
            self.assertEqual(self.client.post(path + "/fix", headers={**self.steward, "Sec-Fetch-Site": "cross-site"}).status_code, 403)
            self.assertEqual(self.client.post(path + "/fix", headers={"X-Mach-Role": "partner"}).status_code, 403)
            self.assertEqual(self.client.post(apply_path, params={"corpus": "15"}, headers={"X-Mach-Role": "partner"}).status_code, 403)
            self.assertEqual(self.client.post(apply_path, params={"corpus": "00"}, headers=self.steward).status_code, 422)
            worker.assert_not_called()
            response = self.client.post(path + "/fix", headers=self.steward)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json(), {"status": "ready"})
            worker.assert_called_once_with(root, "audit-fix")
            self.assertFalse((folder / "working_audit.json").exists())

            response = self.client.post(path, headers=self.steward)
            self.assertEqual(response.status_code, 200)
            worker.assert_called_with(root, "audit-current")
            self.assertEqual(response.json()["corpora"][0]["methods"]["ppr_pagerank"],
                             {"hits": None, "rho": None, "signals": 0})
            self.assertNotIn("reports", response.json())
            self.assertEqual(read_current_audit(root, catalog, working, include_reports=True)["reports"], {})

            working_corpora["15"]["parent_sha256"] = "c" * 64
            write_json(folder / "working_release.json", working)
            self.assertEqual(self.client.post(path, headers=self.steward).status_code, 409)

    def test_quarantine_and_reaudit_work_with_only_a_graph_and_schema(self):
        masked, named, skill, medical = "ANO_00001", "CANDIDATE_01", "SKILL_01", "MEDICAL_01"
        nodes = [{"id": key, "label": key, "type": kind, "key_role": role} for key, kind, role in (
            (masked, "employee", "masked"), (named, "employee", "identified"),
            (skill, "skill", "value"), (medical, "medical_condition", "value"),
        )]
        valid = [[named, "has_skill", skill], [masked, "medical_group", medical]]
        invalid = [[skill, "has_skill", masked], [named, "medical_group", medical]]
        original = {"nodes": nodes, "triples": valid + invalid}
        repaired, quarantined = quarantine_misfiled_edges(original, {"has_skill": "regular", "medical_group": "sensitive"})
        self.assertEqual(repaired, {"nodes": nodes, "triples": valid})
        self.assertEqual(set(quarantined), set(map(tuple, invalid)))
        self.assertEqual(len(original["triples"]), 4)
        self.assertEqual(_audit_repaired_graph(original, 4242, "05")["structural_subjects"], 1)
        result = _audit_repaired_graph(repaired, 4242, "05")
        self.assertEqual(result["structural_subjects"], 0)
        self.assertEqual(result["rows"], [])
        self.assertEqual(result["methods"]["random_global"], {"signals": 1, "hits": None})
        connected = {"nodes": nodes, "triples": valid + [[skill, "related_context", medical]]}
        self.assertEqual(_audit_repaired_graph(connected, 4242, "05")["structural_subjects"], 1)

    def test_graph_preview_reads_a_corpus_without_changing_the_project(self):
        self.assertEqual(self.post("configure", 0, dataset="7", purpose="Kiểm thử", recipient="Đối tác").status_code, 200)
        self.assertEqual(self.client.get("/api/two-key/graph?corpus=15").status_code, 409)
        self.assertEqual(self.post("policy", 1).status_code, 200)
        self.assertEqual(self.client.get("/api/two-key/graph").status_code, 409)
        preview = self.client.get("/api/two-key/graph?corpus=15&target=ANO_00001")
        self.assertEqual(preview.status_code, 200)
        self.assertEqual((preview.json()["corpus"], preview.json()["exposure"], preview.json()["focus"]), ("15", "none", "ANO_00001"))
        self.assertEqual(preview.json()["schema_flags"], 1)
        self.assertEqual(self.client.get("/api/two-key/graph?corpus=05").status_code, 422)
        state = self.client.get("/api/two-key/project", headers=self.steward).json()["state"]
        self.assertEqual((state["revision"], state["graph"]), (2, None))
        self.assertEqual(self.post("build", 2, corpus="15").status_code, 200)
        self.assertEqual(self.client.get("/api/two-key/graph").json()["corpus"], "15")

    def test_stale_revisions_roles_and_publication_are_enforced(self):
        self.assertEqual(self.post("publish", 0).status_code, 409)
        self.assertEqual(self.post("configure", 0, dataset="7", purpose="Kiểm thử", recipient="Đối tác").status_code, 200)
        self.assertEqual(self.post("policy", 0).status_code, 409)
        self.assertEqual(self.client.post("/api/two-key/approve-mitigation", json={"revision": 1}).status_code, 403)
        partner = {"X-Mach-Role": "partner"}
        self.assertEqual(self.client.get("/api/two-key/project", headers=partner).status_code, 403)
        self.assertEqual(self.client.get("/api/two-key/release", headers=partner).status_code, 404)

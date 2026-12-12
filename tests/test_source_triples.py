from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from fastapi.testclient import TestClient

from audit_demo.app import create_app
from audit_demo.service import AuditService
from audit_demo.source_triples import build_simulated_source


class SourceTriplesWebTests(unittest.TestCase):
    path = "/api/source-triples/build"

    def setUp(self):
        workspace = TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.client = TestClient(create_app(AuditService(Path(workspace.name))))
        self.addCleanup(self.client.close)

    def test_builds_repeatable_graph_and_publishes_only_catalog_examples(self):
        response = self.client.post(self.path)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["cache-control"], "no-store")
        result = response.json()
        self.assertEqual((result["nodes"], result["triples"], result["relation_count"]), (1239, 13050, 28))
        self.assertEqual(sum(row["triples"] for row in result["relations"]), result["triples"])
        relations = {row["relation"]: row for row in result["relations"]}
        organization = relations["department_in_branch"]
        self.assertEqual(organization["triples"], 12)
        self.assertEqual(len(organization["examples"]), 12)
        self.assertIn({"subject": "Kỹ thuật nền tảng", "target": "Chi nhánh Hà Nội"}, organization["examples"])
        self.assertEqual({row["relation"] for row in result["relations"] if row["examples"]}, {
            "commune_in_province", "department_in_branch", "skill_in_group", "team_in_department",
        })
        for row in result["relations"]:
            if row["examples"]:
                self.assertEqual(len(row["examples"]), row["triples"])
        self.assertEqual(relations["salary_band"]["triples"], 600)
        self.assertEqual(relations["salary_band"]["examples"], [])
        self.assertEqual(relations["reports_to"]["examples"], [])
        for raw_marker in ("SRC_", "@example.test", "ANO_", "amount_vnd"):
            self.assertNotIn(raw_marker, response.text)
        self.assertEqual(result["manifest"]["seed"], 4242)
        self.assertRegex(result["manifest"]["files"]["source_triples.json"]["sha256"], r"^[0-9a-f]{64}$")
        self.assertEqual(response.content, self.client.post(self.path).content)

    def test_cross_site_build_is_rejected(self):
        response = self.client.post(self.path, headers={"Origin": "https://outside.invalid"})
        self.assertEqual(response.status_code, 403)

    def test_internal_auditor_can_page_all_salary_triples(self):
        build = self.client.post(self.path).json()
        sha = build["manifest"]["files"]["source_triples.json"]["sha256"]
        path = "/api/internal/source-triples/page"
        payload = {"graph_sha256": sha, "relation": "salary_band", "subject_type": "employee",
                   "target_type": "salary_band", "offset": 0, "limit": 10}
        auditor = {"X-Mach-Role": "auditor"}
        self.assertEqual(self.client.post(path, json=payload).status_code, 403)
        self.assertEqual(self.client.post(path, headers={"X-Mach-Role": "partner"}, json=payload).status_code, 403)
        self.assertEqual(self.client.post(path, headers={**auditor, "Origin": "https://outside.invalid"},
                                          json=payload).status_code, 403)
        first_page = self.client.post(path, headers=auditor, json=payload)
        self.assertEqual(first_page.status_code, 200)
        self.assertEqual(first_page.headers["cache-control"], "no-store")
        first = first_page.json()
        self.assertEqual(first["total"], 600)
        self.assertEqual(len(first["rows"]), 10)
        self.assertEqual(first["rows"][0]["head"], {"id": "SRC_00001", "label": "SRC_00001"})
        self.assertTrue(all(row["tail"]["id"].startswith("SALARY_BAND_") for row in first["rows"]))
        last = self.client.post(path, headers=auditor, json={**payload, "offset": 590}).json()
        self.assertEqual(last["rows"][-1]["head"]["id"], "SRC_00600")
        self.assertEqual(self.client.post(path, headers=auditor,
                                          json={**payload, "graph_sha256": "0" * 64}).status_code, 409)

        self.client.app.state.offline_auditoring = True
        _, source, _ = build_simulated_source()
        names = {employee["id"]: employee["full_name"] for employee in source["employees"]}
        direct = self.client.post(path, headers=auditor, json=payload).json()
        self.assertEqual(direct["rows"][0]["head"], {"id": "SRC_00001", "label": names["SRC_00001"]})
        reports_to = self.client.post(path, headers=auditor, json={
            **payload, "relation": "reports_to", "target_type": "employee",
        }).json()["rows"][0]
        for node in (reports_to["head"], reports_to["tail"]):
            self.assertEqual(node["label"], names[node["id"]])
        forwarded = self.client.post(path, headers={**auditor, "X-Forwarded-For": "192.0.2.50"}, json=payload).json()
        self.assertEqual(forwarded, first)

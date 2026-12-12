from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from fastapi.testclient import TestClient

from audit_demo.app import create_app
from audit_demo.service import AuditService
from audit_demo.source_triples import build_simulated_source
from company_rag.two_key_dataset import apply_move, build_base, move_pools
from company_rag.v3_dataset import fingerprint, json_bytes


class TwoKeyMaskingWebTests(unittest.TestCase):
    build_path = "/api/internal/two-key-masking/build"
    page_path = "/api/internal/two-key-masking/page"
    auditor = {"X-Mach-Role": "auditor"}

    def setUp(self):
        workspace = TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.client = TestClient(create_app(AuditService(Path(workspace.name))))
        self.addCleanup(self.client.close)

    def test_build_matches_corpus_00_with_the_same_source(self):
        response = self.client.post(self.build_path, headers=self.auditor)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["cache-control"], "no-store")
        result = response.json()
        plan, source, manifest = build_simulated_source()
        base = build_base(source, plan, manifest["seed"])
        graph, _, _, _ = apply_move(base, move_pools(base), manifest["seed"], "00", plan["move"]["corpora"]["00"])
        self.assertEqual(result["manifest"]["files"]["source.json"], manifest["files"]["source.json"])
        self.assertEqual(result["manifest"]["files"]["release/00.json"], fingerprint(json_bytes(graph)))
        self.assertEqual(response.content, self.client.post(self.build_path, headers=self.auditor).content)
        self.assertEqual(result["masking"], {
            "identified_keys": 600, "masked_keys": 600, "ordinary_triples": 11266,
            "sensitive_triples": 762,
        })
        self.assertEqual((result["nodes"], result["triples"], result["relation_count"]), (1777, 12028, 21))
        self.assertEqual(sum(row["triples"] for row in result["relations"]), result["triples"])
        classifications = {row["relation"]: row["classification"] for row in result["relations"]}
        self.assertEqual({key for key, kind in classifications.items() if kind == "sensitive"},
                         set(plan["release"]["sensitive_relations"]))
        self.assertEqual({key for key, kind in classifications.items() if kind == "ordinary"}, base.ordinary_relations)
        self.assertEqual(set(result), {"nodes", "triples", "relation_count", "relations", "masking", "manifest"})

    def test_local_auditor_can_page_masked_and_named_relationships(self):
        build = self.client.post(self.build_path, headers=self.auditor).json()
        sha = build["manifest"]["files"]["release/00.json"]["sha256"]
        payload = {"graph_sha256": sha, "relation": "salary_band", "subject_type": "masked",
                   "target_type": "salary_band", "offset": 590}
        response = self.client.post(self.page_path, headers=self.auditor, json=payload)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["cache-control"], "no-store")
        data = response.json()
        self.assertEqual(data["total"], 600)
        self.assertEqual(len(data["rows"]), 10)
        for row in data["rows"]:
            self.assertEqual(set(row), {"head", "tail"})
            self.assertEqual(row["head"]["id"], row["head"]["label"])
            self.assertTrue(row["head"]["id"].startswith("ANO_"))
            self.assertTrue(row["tail"]["id"].startswith("SALARY_BAND_"))

        project_response = self.client.post(self.page_path, headers=self.auditor, json={
            **payload, "relation": "works_on_project", "subject_type": "identified",
            "target_type": "project", "offset": 0,
        })
        self.assertEqual(project_response.status_code, 200)
        self.assertEqual(project_response.json()["total"], 705)
        self.assertTrue(all(" " in row["head"]["id"] for row in project_response.json()["rows"]))
        self.assertNotIn("ANO_", project_response.text)
        for marker in ("SRC_", "@example.test", "employee_id", "identities", "move_events"):
            self.assertNotIn(marker, response.text)
            self.assertNotIn(marker, project_response.text)
        self.assertEqual(self.client.post(self.page_path, headers=self.auditor,
                                          json={**payload, "graph_sha256": "0" * 64}).status_code, 409)
        self.assertEqual(self.client.post(self.page_path, headers=self.auditor,
                                          json={**payload, "subject_type": "identified"}).status_code, 404)
        self.assertEqual(self.client.post(self.page_path, headers=self.auditor, json={
            **payload, "relation": "department_in_branch", "subject_type": "department", "target_type": "branch",
        }).status_code, 404)

    def test_build_and_page_are_restricted_to_local_audit_roles(self):
        payload = {"graph_sha256": "0" * 64, "relation": "salary_band",
                   "subject_type": "masked", "target_type": "salary_band"}
        for path in (self.build_path, self.page_path, "/api/internal/full-masking/build", "/api/internal/full-masking/page"):
            for headers in ({}, {"X-Mach-Role": "partner"}, {**self.auditor, "Origin": "https://outside.invalid"}):
                with self.subTest(path=path, headers=headers):
                    response = self.client.post(path, headers=headers, json=payload)
                    self.assertEqual(response.status_code, 403)

    def test_full_masking_keeps_the_facts_and_uses_one_masked_key_per_employee(self):
        path = "/api/internal/full-masking/build"
        response = self.client.post(path, headers=self.auditor)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["cache-control"], "no-store")
        result = response.json()
        two_key = self.client.post(self.build_path, headers=self.auditor).json()
        self.assertEqual(result["masking"], {**two_key["masking"], "identified_keys": 0})
        self.assertEqual((result["nodes"], result["triples"], result["relation_count"]), (1177, 12028, 21))
        self.assertEqual(result["manifest"]["files"]["source.json"], two_key["manifest"]["files"]["source.json"])
        self.assertEqual(response.content, self.client.post(path, headers=self.auditor).content)

        full_sha = result["manifest"]["files"]["release/full.json"]["sha256"]
        old_sha = two_key["manifest"]["files"]["release/00.json"]["sha256"]
        page_path = "/api/internal/full-masking/page"
        payload = {"graph_sha256": full_sha, "relation": "works_on_project", "subject_type": "masked",
                   "target_type": "project", "offset": 700}
        project = self.client.post(page_path, headers=self.auditor, json=payload)
        self.assertEqual(project.status_code, 200)
        self.assertEqual(project.headers["cache-control"], "no-store")
        self.assertEqual(project.json()["total"], 705)
        self.assertEqual(len(project.json()["rows"]), 5)
        salary = self.client.post(page_path, headers=self.auditor, json={
            **payload, "relation": "salary_band", "target_type": "salary_band", "offset": 590,
        })
        self.assertEqual(salary.status_code, 200)
        self.assertEqual(salary.json()["total"], 600)
        for row in project.json()["rows"] + salary.json()["rows"]:
            self.assertEqual(set(row), {"head", "tail"})
            self.assertRegex(row["head"]["id"], r"^ANO_\d{5}$")
            self.assertEqual(row["head"]["id"], row["head"]["label"])
        self.assertEqual(self.client.post(page_path, headers=self.auditor, json={
            **payload, "graph_sha256": old_sha,
        }).status_code, 409)

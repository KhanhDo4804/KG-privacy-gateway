from unittest import TestCase

from fastapi.testclient import TestClient

from audit_demo.app import create_app
from audit_demo.service import AuditService


class CompanyV3WebBoundaries(TestCase):
    def test_retired_company_routes_are_unavailable(self):
        with TestClient(create_app(AuditService())) as client:
            for path in ("inspection", "approved-chunks"):
                response = client.get(f"/api/company-rag/{path}")
                self.assertEqual(response.status_code, 404)
            for path in ("/company", "/deal", "/api/v3/project", "/api/two-key/project", "/api/deal/seeds",
                         "/api/full-mask/auditoring/state"):
                with self.subTest(path=path):
                    self.assertEqual(client.get(path).status_code, 404)

    def test_no_private_inputs_or_legacy_catalog_entry_are_exposed(self):
        with TestClient(create_app(AuditService())) as client:
            catalog = client.get("/api/datasets").json()
            self.assertFalse({"company_rag", "company_minh_hoa", "company_x", "company_x_workflow_v2"}
                             & {dataset["id"] for dataset in catalog["datasets"]})
            self.assertEqual(client.get("/api/audit?dataset=company_minh_hoa&corpus=0").status_code, 404)
            self.assertEqual(client.get("/data/private/company_v3_1/4242/evaluation/public_identity.json").status_code, 404)

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from fastapi.testclient import TestClient

from audit_demo.app import create_app
from audit_demo.service import AuditService
from company_rag.v3_dataset import REGULAR_RELATIONS, SENSITIVE_RELATIONS
from risk_engine.experiment import write_json
from risk_engine.risk_sources import analysis_key


class CompanyV3WebBoundaries(TestCase):
    def test_retired_company_routes_are_unavailable(self):
        with TestClient(create_app(AuditService())) as client:
            for path in ("inspection", "approved-chunks"):
                response = client.get(f"/api/company-rag/{path}")
                self.assertEqual(response.status_code, 404)

    def test_no_private_inputs_or_legacy_catalog_entry_are_exposed(self):
        with TestClient(create_app(AuditService())) as client:
            catalog = client.get("/api/datasets").json()
            self.assertFalse({"company_rag", "company_minh_hoa", "company_x", "company_x_workflow_v2"}
                             & {dataset["id"] for dataset in catalog["datasets"]})
            self.assertEqual(client.get("/api/audit?dataset=company_minh_hoa&corpus=0").status_code, 404)
            self.assertEqual(client.get("/data/private/company_v3_1/4242/evaluation/public_identity.json").status_code, 404)

    def test_configuration_policy_and_release_require_correct_role_and_revision(self):
        labels = {**dict.fromkeys(REGULAR_RELATIONS, "regular"), **dict.fromkeys(SENSITIVE_RELATIONS, "sensitive")}
        with TemporaryDirectory() as root:
            seed = Path(root) / "data/public/company_v3_1/4242"
            write_json(seed / "index.json", {"input_sha256": "a" * 64})
            write_json(seed / "policy.json", {"relation_labels": labels, "version": "v3-1"})
            with TestClient(create_app(AuditService(root))) as client:
                steward = {"X-Mach-Role": "steward"}
                partner = {"X-Mach-Role": "partner"}
                payload = {"revision": 0, "seed": 4242, "purpose": "Nghiên cứu", "recipient": "Đối tác"}
                self.assertEqual(client.post("/api/v3/configure", json=payload, headers=partner).status_code, 403)
                self.assertEqual(client.post("/api/v3/configure", json=payload, headers=steward).status_code, 200)
                self.assertEqual(client.post("/api/v3/configure", json=payload, headers=steward).status_code, 409)
                weakened = {**labels, "salary_band": "regular"}
                self.assertEqual(client.post("/api/v3/policy", json={"revision": 1, "labels": weakened}, headers=steward).status_code, 422)
                self.assertEqual(client.post("/api/v3/policy", json={"revision": 1, "labels": labels}, headers=steward).status_code, 200)
                self.assertEqual(client.post("/api/v3/build", json={"revision": 2}, headers=steward).status_code, 200)
                self.assertEqual(client.post("/api/v3/publish", json={"revision": 3}, headers=steward).status_code, 409)
                self.assertEqual(client.get("/api/v3/release", headers=partner).status_code, 404)

    def test_csv_preview_rejects_unexpected_columns(self):
        with TestClient(create_app(AuditService())) as client:
            response = client.post("/api/v3/preview", headers={"X-Mach-Role": "steward"}, json={
                "nodes": "id,label,type,key_role,private_name\n", "triples": "head,relation,tail\n",
            })
            self.assertEqual(response.status_code, 422)

    def test_risk_sources_exposes_aggregates_and_rejects_partner(self):
        with TemporaryDirectory() as root:
            seed = Path(root) / "data/public/company_v3_1/4242"
            version = "a" * 64
            write_json(seed / "index.json", {"input_sha256": version})
            write_json(seed / "sources/L3-mid.json", {
                "analysis_sha256": analysis_key(version, "L3", "mid"), "seed": 4242, "level": "L3",
                "exposure": "mid", "k": 2,
                "paths": {"subjects": 600, "strict": 1, "informative": 1, "attributes": [], "anchors": [], "channels": []},
                "ablation": [], "contributions": {}, "governance": [],
                "records": [{"subject": "ANO_01234", "public_profile": "PUB_01234"}],
            })
            with TestClient(create_app(AuditService(root))) as client:
                url = "/api/v3/risk-sources?level=L3&exposure=mid"
                result = client.get(url)
                self.assertEqual(result.status_code, 200)
                self.assertEqual(result.json()["paths"]["strict"], 1)
                self.assertNotIn("records", result.json())
                self.assertNotIn("ANO_01234", result.text)
                self.assertNotIn("PUB_01234", result.text)
                self.assertFalse(result.json()["eligible"])
                self.assertEqual(client.get(url, headers={"X-Mach-Role": "partner"}).status_code, 403)

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from fastapi.testclient import TestClient

from audit_demo.app import create_app
from audit_demo.service import AuditService
from audit_demo.two_key_public import PUBLIC_RELATIVE
from risk_engine.experiment import write_json
from risk_engine.two_key_mitigation import digest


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

    def test_stale_revisions_roles_and_publication_are_enforced(self):
        self.assertEqual(self.post("publish", 0).status_code, 409)
        self.assertEqual(self.post("configure", 0, dataset="7", purpose="Kiểm thử", recipient="Đối tác").status_code, 200)
        self.assertEqual(self.post("policy", 0).status_code, 409)
        self.assertEqual(self.client.post("/api/two-key/approve-mitigation", json={"revision": 1}).status_code, 403)
        partner = {"X-Mach-Role": "partner"}
        self.assertEqual(self.client.get("/api/two-key/project", headers=partner).status_code, 403)
        self.assertEqual(self.client.get("/api/two-key/release", headers=partner).status_code, 404)

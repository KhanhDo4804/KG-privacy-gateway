"""Read-only routes of the M&A due-diligence flow: hashes bind every view to the offline summary."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest

from fastapi.testclient import TestClient

from audit_demo.app import create_app
from audit_demo.deal_public import DEAL_RELATIVE
from audit_demo.service import AuditService
from company_rag.v3_dataset import json_bytes


def graph(triples, people=()):
    ids = sorted({node for head, _, tail in triples for node in (head, tail)})
    nodes = [{"id": node, "label": node, "key_role": "masked" if node.startswith("ANO_") else "value",
              "type": "public_person" if node in people else "employee" if node.startswith("ANO_") else "skill"}
             for node in ids]
    return {"nodes": nodes, "triples": [list(fact) for fact in triples]}


class DealWebTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        source = self.root / "data/superseded_full_mask/public/company_v3_1/7"
        release = graph([("ANO_00001", "has_skill", "A"), ("ANO_00001", "has_skill", "B"),
                         ("ANO_00001", "salary_band", "BAND"), ("ANO_00002", "has_skill", "C")])
        public = graph([("PUB_00001", "has_skill", "A"), ("PUB_00001", "has_skill", "B"),
                        ("PUB_00002", "has_skill", "A"), ("PUB_00002", "has_skill", "C"),
                        ("PUB_00003", "has_skill", "C")], people={"PUB_00001", "PUB_00002", "PUB_00003"})
        after = graph([("ANO_00001", "has_skill", "GROUP"), ("ANO_00002", "has_skill", "GROUP")])
        files = {}
        for relative, content in (("release/L2.json", release), ("public_web/mid.json", public),
                                  ("public_web/none.json", {"nodes": [], "triples": []})):
            path = source / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(json_bytes(content))
            files[relative] = sha256(json_bytes(content)).hexdigest()
        deal = self.root / DEAL_RELATIVE / "7"
        deal.mkdir(parents=True)
        (deal / "release_after.json").write_bytes(json_bytes(after))
        summary = {"seed": 7, "level": "L2", "scope": {"regular": ["has_skill"], "sensitive": ["salary_band"]},
                   "cells": {"mid": {"violations": 1}},
                   "files": {"release": files["release/L2.json"], "release_after": sha256(json_bytes(after)).hexdigest(),
                             "public_web": {"none": files["public_web/none.json"], "mid": files["public_web/mid.json"],
                                            "low": "0" * 64, "high": "0" * 64}}}
        (deal / "summary.json").write_text(json.dumps(summary), encoding="utf-8")
        private = self.root / "data/superseded_full_mask/private/company_v3_1/7/evaluation/public_identity.json"
        private.parent.mkdir(parents=True)
        private.write_text('[{"employee_id": "NEVER SERVE", "pub_id": "PUB_00001"}]', encoding="utf-8")
        self.client = TestClient(create_app(AuditService(self.root)))
        self.addCleanup(self.client.close)
        self.auditor = {"X-Mach-Role": "auditor"}

    def test_roles_and_summary(self):
        self.assertEqual(self.client.get("/api/deal/summary?seed=7", headers={"X-Mach-Role": "partner"}).status_code, 403)
        self.assertEqual(self.client.get("/api/deal/seeds", headers=self.auditor).json(), {"seeds": [7]})
        self.assertEqual(self.client.get("/api/deal/summary?seed=7", headers=self.auditor).json()["cells"]["mid"]["violations"], 1)
        self.assertEqual(self.client.get("/api/deal/summary?seed=4242", headers=self.auditor).status_code, 404)

    def test_graph_view_uses_public_graphs_only(self):
        view = self.client.get("/api/deal/graph?seed=7&exposure=mid", headers=self.auditor).json()
        # ANO_00001 shares two anchors with one profile; ANO_00002 shares one with two profiles.
        self.assertEqual(view["focus"], "ANO_00001")
        self.assertEqual(view["common_neighbors"][0], {"id": "PUB_00001", "label": "PUB_00001", "shared": 2})
        self.assertEqual((view["released_anchors"], view["shared_anchors"]), (3, 2))
        self.assertTrue(any(edge["sensitive"] for edge in view["graph"]["edges"]))
        self.assertNotIn("NEVER SERVE", json.dumps(view))
        other = self.client.get("/api/deal/graph?seed=7&exposure=mid&target=ANO_00002", headers=self.auditor).json()
        self.assertEqual(other["focus"], "ANO_00002")
        after = self.client.get("/api/deal/graph?seed=7&exposure=mid&stage=after&target=ANO_00001", headers=self.auditor).json()
        self.assertEqual(after["shared_anchors"], 0)
        self.assertEqual(self.client.get("/api/deal/graph?seed=7&exposure=mid&target=ANO_09999", headers=self.auditor).status_code, 404)
        self.assertEqual(self.client.get("/api/deal/graph?seed=7&exposure=top", headers=self.auditor).status_code, 422)

    def test_a_file_that_changed_after_the_summary_is_refused(self):
        path = self.root / "data/superseded_full_mask/public/company_v3_1/7/public_web/mid.json"
        path.write_bytes(path.read_bytes().replace(b"PUB_00003", b"PUB_00004"))
        self.assertEqual(self.client.get("/api/deal/graph?seed=7&exposure=mid", headers=self.auditor).status_code, 503)
        self.assertEqual(self.client.get("/api/deal/graph?seed=7&exposure=low", headers=self.auditor).status_code, 503)

    def test_private_files_are_not_served(self):
        for path in ("/api/deal/identities", "/api/deal/public_identity",
                     "/data/superseded_full_mask/private/company_v3_1/7/evaluation/public_identity.json"):
            self.assertEqual(self.client.get(path, headers=self.auditor).status_code, 404)


if __name__ == "__main__":
    unittest.main()

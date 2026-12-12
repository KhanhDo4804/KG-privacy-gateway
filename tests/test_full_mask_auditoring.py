from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from risk_engine.full_mask_auditoring import (
    SCHEMA, SEED, WORKING_RELEASE, audit_release, digest, folder, generalize, read_working, write_json,
)


def node(key, kind, role="value"):
    return {"id": key, "label": key, "type": kind, "key_role": role}


RELEASE = {
    "nodes": [node("ANO_1", "employee", "masked"), node("SKILL_A", "skill"), node("GROUP_1", "skill_group"),
              node("YEAR_2016", "year"), node("PROJ_1", "project"), node("BRANCH_1", "branch"),
              node("SALARY_BAND_02", "salary_band")],
    "triples": [["ANO_1", "has_skill", "SKILL_A"], ["ANO_1", "joined_year", "YEAR_2016"],
                ["ANO_1", "works_on_project", "PROJ_1"], ["ANO_1", "works_at_branch", "BRANCH_1"],
                ["ANO_1", "salary_band", "SALARY_BAND_02"], ["SKILL_A", "skill_in_group", "GROUP_1"]],
}
CLASSES = {"has_skill": "ordinary", "joined_year": "ordinary", "works_on_project": "ordinary",
           "works_at_branch": "ordinary", "salary_band": "sensitive"}


class FullMaskFixTests(unittest.TestCase):
    def test_generalize_moves_values_one_level_up_and_keeps_sensitive_facts(self):
        graph, changes = generalize(RELEASE)
        triples = {tuple(triple) for triple in graph["triples"]}
        self.assertIn(("ANO_1", "has_skill", "GROUP_1"), triples)
        self.assertIn(("ANO_1", "joined_year", "YEAR_RANGE_2016_2018"), triples)
        self.assertIn(("ANO_1", "salary_band", "SALARY_BAND_02"), triples)
        self.assertEqual(len(changes), 2)
        self.assertIn("YEAR_RANGE_2016_2018", {row["id"] for row in graph["nodes"]})

    def test_existing_working_release_keeps_only_generalization(self):
        graph, _ = generalize(RELEASE)
        fixes = {"generalize": {"graph": graph, "graph_sha256": digest(graph)},
                 "rare": {"graph": RELEASE, "graph_sha256": digest(RELEASE)}}
        legacy = {"schema": SCHEMA, "seed": SEED, "parent_sha256": digest(RELEASE), "fixes": fixes,
                  "release_sha256": digest({fix: entry["graph_sha256"] for fix, entry in fixes.items()})}
        with TemporaryDirectory() as workspace:
            root = Path(workspace)
            write_json(folder(root) / WORKING_RELEASE, legacy)
            active = read_working(root, legacy["parent_sha256"])
        self.assertEqual(set(active["fixes"]), {"generalize"})
        self.assertEqual(active["fixes"]["generalize"]["graph_sha256"], digest(graph))
        self.assertEqual(active["release_sha256"], digest({"generalize": digest(graph)}))
        self.assertNotEqual(active["release_sha256"], legacy["release_sha256"])


class FullMaskAuditTests(unittest.TestCase):
    def test_a_correct_profile_counts_as_a_hit_and_discloses_sensitive_facts(self):
        public = {
            "nodes": [node("PUB_1", "public_person", "identified"), node("PUB_2", "public_person", "identified"),
                      node("SKILL_A", "skill"), node("PROJ_1", "project"), node("YEAR_2016", "year")],
            "triples": [["PUB_1", "has_skill", "SKILL_A"], ["PUB_1", "works_on_project", "PROJ_1"],
                        ["PUB_2", "joined_year", "YEAR_2016"]],
        }
        cell, rows = audit_release(RELEASE, public, CLASSES, {"ANO_1": {"PUB_1"}}, {"ANO_1": "Người thử"}, {}, "test")
        self.assertEqual((cell["subjects"], cell["candidates"], cell["violations"], cell["sensitive_facts"]), (1, 2, 1, 1))
        self.assertEqual(cell["methods"]["common_neighbors"]["hits"], 1)
        self.assertEqual(cell["methods"]["common_neighbors"]["sensitive_facts_disclosed"], 1)
        self.assertEqual(rows[0]["profile"], "PUB_1")
        self.assertEqual({anchor["relation"] for anchor in rows[0]["shared_anchors"]}, {"has_skill", "works_on_project"})


class FullMaskRouteTests(unittest.TestCase):
    def setUp(self):
        from fastapi.testclient import TestClient

        from audit_demo.app import create_app
        from audit_demo.service import AuditService

        workspace = TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.app = create_app(AuditService(Path(workspace.name)))
        self.client = TestClient(self.app)
        self.addCleanup(self.client.close)
        self.auditor = {"X-Mach-Role": "auditor"}

    def test_routes_need_the_offline_presentation(self):
        self.assertEqual(self.client.get("/api/full-mask/auditoring/state", headers=self.auditor).status_code, 403)
        self.assertEqual(self.client.post("/api/full-mask/auditoring", headers=self.auditor).status_code, 403)

    def test_fix_builds_the_generalized_release_in_the_evaluator(self):
        self.app.state.offline_auditoring = True
        state = {"fixed": True, "changes": {"generalize": {"changed": 2}}}
        with patch("audit_demo.full_mask_auditoring.run_worker") as worker, \
                patch("audit_demo.full_mask_auditoring.current_fix", return_value=state):
            response = self.client.post("/api/full-mask/auditoring/fix", headers=self.auditor)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["cache-control"], "no-store")
        self.assertEqual(response.json(), state)
        self.assertEqual(worker.call_args.args[1:], ("fix",))
        self.assertEqual(self.client.get("/api/full-mask/auditoring/state", headers={"X-Mach-Role": "partner"}).status_code, 403)


if __name__ == "__main__":
    unittest.main()

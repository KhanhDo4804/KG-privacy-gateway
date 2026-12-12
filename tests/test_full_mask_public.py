from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from audit_demo.full_mask_public import _preview, case_order, match_edges
from audit_demo.masking import _mask_graph
from audit_demo.two_key_public import PUBLIC_RELATIVE
from company_rag.two_key_dataset import PLAN


class MatchEdgeTests(unittest.TestCase):
    def test_edges_match_only_on_the_same_relation_and_value(self):
        release = {"ANO_1": {("ANO_1", "has_skill", "SKILL_01"), ("ANO_1", "joined_year", "YEAR_2016"),
                             ("ANO_1", "salary_band", "SALARY_BAND_02")}}
        public = {
            "PUB_1": {("PUB_1", "has_skill", "SKILL_01"), ("PUB_1", "joined_year", "YEAR_2016")},
            "PUB_2": {("PUB_2", "graduated_year", "YEAR_2016")},
        }
        matches = match_edges(release, public)
        self.assertEqual(set(matches["ANO_1"]), {"PUB_1"})
        self.assertEqual(len(matches["ANO_1"]["PUB_1"]), 2)

    def test_cases_need_a_clear_first_profile_and_smaller_pictures_come_first(self):
        def pairs(total):
            return [(("ANO", "r", str(index)), ("PUB", "r", str(index))) for index in range(total)]
        matches = {
            "ANO_A": {"PUB_1": pairs(5), "PUB_2": pairs(3)},
            "ANO_B": {"PUB_1": pairs(6), "PUB_3": pairs(1)},
            "ANO_C": {"PUB_4": pairs(9)},
            "ANO_D": {},
        }
        release = {"ANO_A": set(range(4)), "ANO_B": set(range(20)), "ANO_C": set(range(10)), "ANO_D": set()}
        public = {"PUB_1": set(range(6)), "PUB_2": set(range(3)), "PUB_3": set(range(2)), "PUB_4": set(range(9))}
        self.assertEqual(case_order(matches, release, public), ["ANO_C", "ANO_B"])


class FullMaskEndpointTests(unittest.TestCase):
    def setUp(self):
        from fastapi.testclient import TestClient

        from audit_demo.app import create_app
        from audit_demo.service import AuditService

        _preview.cache_clear()
        self.addCleanup(_preview.cache_clear)
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        public_root = root / PUBLIC_RELATIVE
        _, release, _, classes, _ = _mask_graph("full")
        masked = sorted(row["id"] for row in release["nodes"] if row["key_role"] == "masked")
        own = sorted(tuple(edge) for edge in release["triples"] if edge[0] == masked[0])
        values = {row["id"]: row for row in release["nodes"]}
        # PUB_00001 repeats every ordinary edge of one key, so that key has the widest gap and comes first.
        shared = [edge for edge in own if classes.get(edge[1]) == "ordinary"]
        profiles = [{"id": key, "label": key, "type": "public_person", "key_role": "identified"}
                    for key in (f"PUB_{index:05d}" for index in range(1, 7))]
        triples = [["PUB_00001", relation, value] for _, relation, value in shared]
        triples.extend([profile["id"], shared[0][1], shared[0][2]] for profile in profiles[1:])
        used = {value for _, _, value in shared}
        graph = {"nodes": profiles + [values[key] for key in sorted(used)], "triples": triples}
        path = public_root / "4242/public_web/mid.json"
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps(graph), encoding="utf-8")
        catalog = {"datasets": {"4242": {"plan_sha256": sha256(PLAN.read_bytes()).hexdigest(), "corpora": {},
                                         "public_hashes": {"mid": sha256(path.read_bytes()).hexdigest()}}},
                   "labels": {}}
        (public_root / "catalog.json").write_text(json.dumps(catalog), encoding="utf-8")
        self.focus = masked[0]
        self.shared = len(shared)
        self.client = TestClient(create_app(AuditService(root)))
        self.addCleanup(self.client.close)

    def test_merges_both_graphs_and_returns_matched_edges(self):
        path = "/api/two-key/over-masking-full"
        with patch("audit_demo.full_mask_public.CASES", 600):
            response = self.client.get(path, headers={"X-Mach-Role": "auditor"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["cache-control"], "no-store")
        body = response.json()
        merge = body["merge"]
        self.assertEqual(merge["public"]["people"], 6)
        self.assertEqual(merge["merged"]["nodes"], merge["release"]["nodes"] + merge["public"]["nodes"] - merge["shared_values"])
        self.assertNotIn("SRC_", response.text)
        sample = next(item for item in body["cases"] if item["focus"] == self.focus)
        for item in body["cases"]:
            counts = [row["matched"] for row in item["ranking"]] + [0]
            self.assertGreaterEqual(counts[0] - counts[1], 4)
        ranked = [f"PUB_{index:05d}" for index in range(1, 6)]
        self.assertEqual(sample["candidates"], 6)
        self.assertEqual([(row["id"], row["matched"]) for row in sample["ranking"]],
                         list(zip(ranked, [self.shared, 1, 1, 1, 1])))
        for stage in ("public", "match"):
            self.assertEqual([node["id"] for node in sample[stage]["graph"]["nodes"] if node["role"] == "public"],
                             ranked)
        release = {(edge["relation"], edge["target"]) for edge in sample["release"]["graph"]["edges"]}
        match = sample["match"]["graph"]["edges"]
        matched = [edge for edge in match if edge["side"] == "public"]
        self.assertEqual(len(matched), self.shared + 4)
        self.assertTrue(all((edge["relation"], edge["target"]) in release for edge in matched))
        kept = {(edge["relation"], edge["target"]) for edge in match if edge["side"] == "release"}
        self.assertEqual(kept, release)
        self.assertEqual(self.client.get(path, headers={"X-Mach-Role": "partner"}).status_code, 403)


if __name__ == "__main__":
    unittest.main()

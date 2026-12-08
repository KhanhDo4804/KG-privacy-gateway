import unittest

from risk_engine.v3 import AssessmentGraph, rank


def graph(triples, *, hub_fraction=1.0, identified=("PUB_00001", "PUB_00002")):
    ids = {"ANO_00001", *identified, *(node for head, _, tail in triples for node in (head, tail))}
    nodes = [{"id": node, "label": node, "type": "province" if node.startswith("PROV") else "fixture",
              "key_role": "masked" if node.startswith("ANO_") else "identified" if node in identified else "value"}
             for node in sorted(ids)]
    return AssessmentGraph({"nodes": nodes, "triples": triples}, {"nodes": [], "triples": []}, hub_fraction)


class RiskV3(unittest.TestCase):
    def test_rule_respects_one_and_two_intermediate_nodes(self):
        target = "ANO_00001"
        graph_data = graph([(target, "born_in", "COMMUNE"), ("COMMUNE", "commune_in_province", "PROVINCE"),
                            ("PUB_00002", "hometown", "PROVINCE"), ("PUB_00001", "born_in", "COMMUNE")])
        self.assertEqual(graph_data.shortest(target, {"PUB_00001"}, 1), [target, "COMMUNE", "PUB_00001"])
        self.assertEqual(graph_data.shortest(target, {"PUB_00002"}, 1), [])
        self.assertEqual(graph_data.shortest(target, {"PUB_00002"}, 2), [target, "COMMUNE", "PROVINCE", "PUB_00002"])
        self.assertEqual(graph_data.examples(target, {"PUB_00002"}, 2, 5),
                         [[target, "COMMUNE", "PROVINCE", "PUB_00002"]])

    def test_hub_keeps_strict_path_and_blocks_informative_and_khop(self):
        target, candidate = "ANO_00001", "PUB_00001"
        graph_data = graph([(target, "has_skill", "HUB"), (candidate, "has_skill", "HUB"),
                            ("PUB_00002", "has_skill", "HUB"), ("OTHER", "has_skill", "HUB")])
        self.assertIn("HUB", graph_data.hubs)
        self.assertTrue(graph_data.shortest(target, {candidate}, 1))
        self.assertEqual(graph_data.shortest(target, {candidate}, 1, informative=True), [])
        self.assertEqual(graph_data.khop_scores(target, 2), [{}, {}, {}])

    def test_qi_matches_ancestors_and_abstains_on_multiple_compatible_nodes(self):
        target = "ANO_00001"
        triples = [(target, "born_in", "COMMUNE"), ("COMMUNE", "commune_in_province", "PROV_01"),
                   (target, "works_at_branch", "BRANCH_01"), (target, "graduated_from", "SCHOOL"),
                   (target, "joined_year", "YEAR_2021")]
        for candidate in ("PUB_00001", "PUB_00002"):
            triples.extend([(candidate, "born_in", "PROV_01"), (candidate, "works_in_city", "PROV_01"),
                            (candidate, "graduated_from", "SCHOOL")])
        ambiguous = graph(triples)
        self.assertEqual(set(ambiguous.qi_scores(target)), set(ambiguous.candidates))
        self.assertIsNone(rank(ambiguous.qi_scores(target), ambiguous.candidates, unique_set=True)["prediction"])
        distinct = graph(triples + [("PUB_00002", "joined_year", "YEAR_2022")])
        self.assertEqual(distinct.conflicts(target, "PUB_00002"), ["joined_year"])
        self.assertEqual(rank(distinct.qi_scores(target), distinct.candidates, unique_set=True)["prediction"], "PUB_00001")
        self.assertNotIn("PUB_00001", graph([fact for fact in triples if fact != ("PUB_00001", "graduated_from", "SCHOOL")]).qi_scores(target))
        self.assertNotIn("PUB_00001", graph(triples + [("PUB_00001", "hometown", "PROV_01")]).qi_scores(target))

    def test_khop_sums_simple_paths_with_intermediate_degree_weights(self):
        target = "ANO_00001"
        graph_data = graph([(target, "x", "A"), ("A", "x", "PUB_00001"), ("A", "x", "B"),
                            ("B", "x", "PUB_00001"), ("B", "x", "PUB_00002")], hub_fraction=2.0)
        scores = graph_data.khop_scores(target, 2)
        self.assertAlmostEqual(scores[1]["PUB_00001"], 1 / 3)
        self.assertAlmostEqual(scores[2]["PUB_00001"], 1 / 3 + 1 / 9)
        self.assertAlmostEqual(scores[2]["PUB_00002"], 1 / 9)

    def test_candidate_pool_contains_only_public_profiles(self):
        case = graph([], identified=("EMP_00001", "PUB_00002", "PUB_00003"))
        self.assertEqual(case.candidates, ["PUB_00002", "PUB_00003"])

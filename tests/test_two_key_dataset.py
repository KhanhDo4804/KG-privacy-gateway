import json
import unittest

from company_rag.two_key_dataset import BaseRelease, PLAN, apply_move, dataset_configuration, move_pools
from company_rag.two_key_profile import graph_density
from risk_engine.two_key_policy import release_gate, release_utility, rule_witnesses


class TwoKeyReleaseTests(unittest.TestCase):
    def test_fixed_move_keeps_pair_and_counts_later_collision(self):
        relation = "collaborates_with"
        triples = [("An", relation, "Binh"), ("Binh", relation, "An")]
        ids = [{"identified_key": "An", "masked_key": "ANO_00001"},
               {"identified_key": "Binh", "masked_key": "ANO_00002"}]
        base = BaseRelease([], triples, ids, {}, {relation})
        result, rows, counts, _ = apply_move(base, move_pools(base), 4242, "fix1", {"fixed_k": 1})
        self.assertEqual(result["triples"], [("ANO_00001", relation, "Binh"), ("Binh", relation, "ANO_00001")])
        self.assertEqual({row["subject"] for row in rows}, {"ANO_00001"})
        self.assertEqual(counts["moved_edges"], 2)
        self.assertEqual(counts["subjects_over_quota"], 1)
        self.assertEqual(counts["collision_units"], 1)
        self.assertEqual(counts["mirror_pair_collision_units"], 1)

    def test_nested_move_inherits_exact_edges_and_adds_to_quota(self):
        triples = [("An", "has_skill", f"SKILL_{index:02d}") for index in range(20)]
        base = BaseRelease([], triples, [{"identified_key": "An", "masked_key": "ANO_00001"}], {}, {"has_skill"})
        pool = move_pools(base)
        _, _, _, first = apply_move(base, pool, 4242, "10", {"rate": .10})
        result, rows, counts, second = apply_move(base, pool, 4242, "15_nested", {"rate": .15}, first)
        self.assertEqual(len(result["triples"]), len(triples))
        self.assertEqual({key: second[key] for key in first}, first)
        self.assertEqual(sum(row["inherited"] for row in rows), 2)
        self.assertEqual(counts["moved_edges"], 3)

    def test_mixed_queries_are_visible_at_gate_with_no_numeric_error(self):
        plan = json.loads(PLAN.read_bytes())
        identities = [{"identified_key": "An", "masked_key": "ANO_00001"}]
        triples = [("An", "belongs_to_department", "DEP_1"), ("ANO_00001", "salary_band", "BAND_1")]
        base = BaseRelease([], triples, identities, {}, {"belongs_to_department"})
        graph = {"triples": triples}
        utility = release_utility(graph, base, plan)
        gate = release_gate(graph, base, utility, 0, plan["policy"], approved=True)
        self.assertTrue(gate["passed"])
        self.assertEqual(gate["median_relative_error"], 0)
        self.assertEqual(gate["unanswerable_query_count"], 2)
        self.assertTrue(all(query["median_relative_error"] is None for query in utility["queries"]
                            if query["status"] == "unanswerable"))

    def test_people_pair_counts_once_and_shared_neighbor_excludes_self(self):
        ordinary = {("An", "collaborates_with", "Binh"), ("Binh", "collaborates_with", "An"),
                    ("An", "reports_to", "Binh")}
        density = graph_density(ordinary, {"An", "Binh"})
        self.assertEqual(density["multiple_relation_pairs_between_subjects"], 1)
        self.assertEqual(density["multiple_relation_pairs"], 2)
        event = {"after": ("ANO_00001", "collaborates_with", "Binh")}
        release = {"triples": [event["after"], ("An", "reports_to", "Binh")]}
        witness = rule_witnesses(release, [{"identified_key": "An", "masked_key": "ANO_00001"}], [event])
        self.assertEqual(witness[0]["common_neighbors"], [
            {"node": "Binh", "masked_edges": [["collaborates_with", True]], "identified_relations": ["reports_to"]},
        ])

    def test_size_variant_uses_only_declared_seed_and_corpora(self):
        plan = json.loads(PLAN.read_bytes())
        selected, corpora = dataset_configuration(plan, 4242, "size_2000")
        self.assertEqual(selected["source"]["employee_count"], 2000)
        self.assertEqual(set(corpora), {"00", "15", "fix3"})
        self.assertEqual(plan["source"]["employee_count"], 600)
        with self.assertRaises(ValueError):
            dataset_configuration(plan, 7, "size_2000")

import json
import unittest

from company_rag.two_key_dataset import (INVERSE, INVERSE_PLAN, BaseRelease, PLAN, apply_move, build_base,
                                         dataset_configuration, destination_for, move_pools)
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

    def test_inverse_direction_is_a_separate_move_unit_and_keeps_the_fact(self):
        triples = [("An", "belongs_to_department", "DEP_1"), ("DEP_1", "department_has_member", "An")]
        ids = [{"identified_key": "An", "masked_key": "ANO_00001"}]
        base = BaseRelease([], triples, ids, {}, {"belongs_to_department", "department_has_member"},
                           {"belongs_to_department": "department_has_member"})
        self.assertEqual(sorted(map(len, move_pools(base)["ANO_00001"])), [1, 1])
        _, rows, _, _ = apply_move(base, move_pools(base), 4242, "fix1", {"fixed_k": 1})
        self.assertEqual(len(rows), 1)
        moved = rows[0]["after"]
        release = {"triples": sorted({moved, *triples} - {rows[0]["before"]})}
        # The direction left on the named node still links the masked key to its own name.
        self.assertEqual(len(rule_witnesses(release, ids, rows)), 1)
        plan = json.loads(INVERSE_PLAN.read_bytes())
        utility = release_utility(release, base, plan)
        self.assertEqual(utility["retained_ordinary_fraction"], 1.0)

    def test_inverse_plan_adds_reverse_triples_only_for_declared_relations(self):
        from company_rag.v3_source import build_source
        from company_rag.v3_dataset import GEOGRAPHY
        plan = json.loads(INVERSE_PLAN.read_bytes())
        self.assertEqual(json.loads(PLAN.read_bytes())["source"], plan["source"])
        source = build_source(plan, json.loads(GEOGRAPHY.read_bytes()), plan["default_seed"])
        one_way = build_base(source, json.loads(PLAN.read_bytes()), plan["default_seed"])
        two_way = build_base(source, plan, plan["default_seed"])
        inverses = plan["release"]["inverse_relations"]
        forward = [t for t in one_way.triples if t[1] in inverses]
        self.assertEqual(set(two_way.triples) - set(one_way.triples), {(t, inverses[r], h) for h, r, t in forward})
        self.assertEqual(two_way.inverses, inverses)
        self.assertGreater(two_way.density["with_inverse"]["mean_multiple_relation_pairs"],
                           one_way.density["with_collaboration"]["mean_multiple_relation_pairs"])
        self.assertEqual(dataset_configuration(plan, 7, INVERSE)[0], plan)
        with self.assertRaises(ValueError):
            dataset_configuration(plan, 11, INVERSE)
        self.assertEqual(destination_for(4242, INVERSE).parent.name, "company_v3_3")

    def test_size_variant_uses_only_declared_seed_and_corpora(self):
        plan = json.loads(PLAN.read_bytes())
        selected, corpora = dataset_configuration(plan, 4242, "size_2000")
        self.assertEqual(selected["source"]["employee_count"], 2000)
        self.assertEqual(set(corpora), {"00", "15", "fix3"})
        self.assertEqual(plan["source"]["employee_count"], 600)
        with self.assertRaises(ValueError):
            dataset_configuration(plan, 7, "size_2000")

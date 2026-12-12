import json
import unittest

from company_rag.two_key_dataset import PLAN, BaseRelease
from risk_engine.two_key_diagnostic import rank_details
from risk_engine.two_key_mitigation import aggregate_tables, apply_solution, label_sample, schema_audit
from risk_engine.two_key_policy import rule_witnesses


def node(key, role, kind):
    return {"id": key, "label": key, "key_role": role, "type": kind}


class TwoKeyMitigationTests(unittest.TestCase):
    def setUp(self):
        self.plan = json.loads(PLAN.read_bytes())
        self.policy = self.plan["policy"]
        self.name = "An"
        self.masked = "ANO_00001"
        self.nodes = sorted([node(self.name, "identified", "employee"), node(self.masked, "masked", "employee"),
                             node("YEAR_2025", "value", "year"), node("BAND_1", "value", "salary_band")],
                            key=lambda row: row["id"])
        self.before = (self.name, "joined_year", "YEAR_2025")
        self.after = (self.masked, "joined_year", "YEAR_2025")
        self.other = (self.name, "graduated_year", "YEAR_2025")
        self.sensitive = (self.masked, "salary_band", "BAND_1")
        self.base = BaseRelease(self.nodes, sorted([self.before, self.other, self.sensitive]),
                                [{"employee_id": "test", "identified_key": self.name, "masked_key": self.masked}],
                                {}, {"joined_year", "graduated_year"})
        self.graph = {"nodes": self.nodes, "triples": sorted([self.after, self.other, self.sensitive])}
        self.journal = [{"before": self.before, "after": self.after}]

    def test_repair_is_corpus_00_and_rekey_preserves_sensitive(self):
        self.assertEqual(len(rule_witnesses(self.graph, self.base.identities, self.journal)), 1)
        restored, _ = apply_solution(self.graph, self.base, self.journal, "A", self.policy)
        self.assertEqual(restored, {"nodes": self.base.nodes, "triples": self.base.triples})
        rekeyed, _ = apply_solution(self.graph, self.base, self.journal, "C", self.policy)
        self.assertIn(self.sensitive, rekeyed["triples"])
        self.assertTrue(any(row["id"].startswith("MSK_") and row["key_role"] == "value" for row in rekeyed["nodes"]))
        self.assertEqual(rule_witnesses(rekeyed, self.base.identities, []), [])

    def test_generalization_alignment_and_rare_removal(self):
        generalized, _ = apply_solution(self.graph, self.base, self.journal, "D", self.policy)
        self.assertIn((self.masked, "joined_year", "YEAR_RANGE_2025_2027"), generalized["triples"])
        rare, _ = apply_solution(self.graph, self.base, self.journal, "E", self.policy)
        self.assertEqual(set(rare["triples"]), {self.other, self.sensitive})

    def test_schema_and_label_sample_use_the_same_truth_set(self):
        self.assertEqual(schema_audit(self.graph, self.base, self.journal)["true_positives"], 1)
        sample = label_sample(self.graph, self.base, self.journal, self.policy, 4242, "15")
        self.assertEqual((sample["sample_size"], sample["moved_in_sample"]), (2, 1))
        self.assertEqual(sample["sample_sizes_for_detection"], {"0.05": 59, "0.1": 29, "0.15": 19})

    def test_one_way_export_and_pair_labelling_remove_the_inverse_bridge(self):
        name, masked = self.name, self.masked
        forward = (name, "belongs_to_department", "DEP_1")
        reverse = ("DEP_1", "department_has_member", name)
        nodes = sorted([*self.nodes, node("DEP_1", "value", "department")], key=lambda row: row["id"])
        base = BaseRelease(nodes, sorted([forward, reverse, self.sensitive]), self.base.identities, {},
                           {"belongs_to_department", "department_has_member"},
                           {"belongs_to_department": "department_has_member"})
        moved = (masked, "belongs_to_department", "DEP_1")
        graph = {"nodes": nodes, "triples": sorted([moved, reverse, self.sensitive])}
        journal = [{"before": forward, "after": moved}]
        self.assertEqual(len(rule_witnesses(graph, base.identities, journal)), 1)
        one_way, changes = apply_solution(graph, base, journal, "L", self.policy)
        self.assertEqual(set(one_way["triples"]), {moved, self.sensitive})
        self.assertEqual(changes["changes_by_relation"], {"department_has_member": 1})
        paired, _ = apply_solution(graph, base, journal, "M", self.policy)
        self.assertEqual(set(paired["triples"]), {moved, ("DEP_1", "department_has_member", masked), self.sensitive})
        for proposal in (one_way, paired):
            self.assertEqual(rule_witnesses(proposal, base.identities, []), [])
        with self.assertRaises(ValueError):
            apply_solution(self.graph, self.base, self.journal, "L", self.policy)

    def test_aggregate_omits_small_cells_and_preserves_deficit(self):
        ids = [{"identified_key": f"Name {i}", "employee_id": f"person-{i}"} for i in range(6)]
        triples = [(entry["identified_key"], "works_at_branch", "BRANCH_1") for entry in ids]
        people = [{"id": entry["employee_id"], "salary_band": "BAND_1" if i < 5 else "BAND_2",
                   "medical_condition": None, "treatment": None, "disability_status": None}
                  for i, entry in enumerate(ids)]
        base = BaseRelease([], triples, ids, {}, {"works_at_branch"})
        tables, utility = aggregate_tables(base, {"employees": people}, self.plan)
        key = "headcount_by_branch_salary_band"
        self.assertEqual(tables[key], [{"dimensions": ["BRANCH_1", "BAND_1"], "count": 5}])
        self.assertEqual(utility["query_utility"][key]["suppressed_positive_cells"], 1)
        self.assertEqual(utility["queries_with_at_least_one_available_cell"], 1)

    def test_rank_reports_ties_and_higher_candidates_separately(self):
        ranks = rank_details({"a": 1, "b": 1, "c": 2}, "a", ["a", "b", "c", "d"])
        self.assertEqual((ranks["rank_first"], ranks["rank_last"], ranks["midrank"]), (2, 3, 2.5))
        self.assertEqual((ranks["other_tied_candidates"], ranks["higher_candidates"]), (1, 1))
        self.assertFalse(ranks["hit"])

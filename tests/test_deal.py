"""Small known graphs for the M&A due-diligence flow (full mask, paper rule, paper methods)."""
import unittest
from unittest.mock import patch

from fb15k_demo.baselines import STRUCTURAL
from risk_engine import deal
from risk_engine.ablation import Intervention
from risk_engine.scoring import METHODS


IND, PUB, OTHER = "ANO_00001", "PUB_00001", "PUB_00002"


def snapshot(triples):
    ids = sorted({node for head, _, tail in triples for node in (head, tail)})
    nodes = []
    for node in ids:
        if node.startswith("ANO_"):
            kind, role = "employee", "masked"
        elif node.startswith("PUB_"):
            kind, role = "public_person", "identified"
        else:
            kind, role = ("skill_group" if node.startswith("SKILL_GROUP") else "value"), "value"
        nodes.append({"id": node, "label": node, "type": kind, "key_role": role})
    return {"nodes": nodes, "triples": [list(fact) for fact in triples]}


def scored(hits, *, control=0.5, queries=("exact",), disclosed=0, retained=1.0):
    """A summary in the shape `deal.summarize` returns, for the greedy and ranking logic."""
    methods = {name: {"hits": hits if name == "jaccard" else 0, "sensitive_facts_disclosed": disclosed}
               for name in METHODS}
    rows = [{"query": f"q{index}", "status": status, "median_relative_error": 0.0 if status == "exact" else None}
            for index, status in enumerate(queries)]
    checks = {"exploitation": hits <= control, "queries": "lost" not in queries}
    return {"methods": methods, "strongest": "jaccard", "excess": hits - control, "checks": checks,
            "technical_gate": all(checks.values()),
            "utility": {"retained_ordinary_fraction": retained, "queries": rows}}


class DealRules(unittest.TestCase):
    def test_wilson_interval_brackets_the_rate(self):
        self.assertIsNone(deal.wilson(0, 0))
        low, high = deal.wilson(5, 10)
        self.assertLess(low, 0.5)
        self.assertGreater(high, 0.5)
        self.assertEqual(deal.wilson(0, 10)[0], 0.0)

    def test_generalize_moves_a_field_to_its_parent(self):
        release = snapshot([(IND, "joined_year", "YEAR_2021"), (IND, "has_skill", "SKILL_01"),
                            ("SKILL_01", "skill_in_group", "SKILL_GROUP_DATA")])
        years, count = deal.apply_option(release, {"nodes": [], "triples": []},
                                         Intervention("generalize-joined_year", "generalize", "joined_year"))
        self.assertEqual(count, 1)
        self.assertIn((IND, "joined_year", "YEAR_RANGE_2019_2021"), set(map(tuple, years["triples"])))
        skills, count = deal.apply_option(release, {"nodes": [], "triples": []},
                                          Intervention("generalize-has_skill", "generalize", "has_skill"))
        self.assertEqual(count, 1)
        facts = set(map(tuple, skills["triples"]))
        self.assertIn((IND, "has_skill", "SKILL_GROUP_DATA"), facts)
        self.assertNotIn((IND, "has_skill", "SKILL_01"), facts)

    def test_expected_control_is_a_uniform_pick_among_two_hop_profiles(self):
        release = snapshot([(IND, "has_skill", "A")])
        public = snapshot([(PUB, "has_skill", "A"), (OTHER, "has_skill", "A")])
        data = {"policy/policy.json": {"hub_fraction": 10.0},
                "evaluation/public_identity.json": [{"employee_id": "E1", "pub_id": PUB},
                                                    {"employee_id": None, "pub_id": OTHER}]}
        identities = [{"employee_id": "E1", "masked_key": IND}]
        self.assertAlmostEqual(deal.expected_control(release, public, data, identities), 0.5)

    def test_gate_compares_the_strongest_method_with_the_control(self):
        cell = {"subjects": 10, "candidates": 20, "violations": {"strict": {"count": 4}},
                "methods": {name: {"hits": 3 if name == "adamic_adar" else 1, "answered": 10, "rho": 0.1,
                                   "coverage": 1.0, "precision": 0.1, "mrr": 0.2} for name in METHODS},
                "sensitive_exposure": {"by_linkage": {name: {"attributes": 2} for name in METHODS}}}
        usable = {"queries": [{"status": "coarse", "median_relative_error": None},
                              {"status": "exact", "median_relative_error": 0.1}]}
        thresholds = {"max_median_relative_error": 0.2}
        summary = deal.summarize(cell, usable, thresholds, 3.5)
        self.assertEqual(summary["strongest"], "adamic_adar")
        self.assertEqual(summary["violations"], 4)
        self.assertTrue(summary["technical_gate"])
        self.assertFalse(deal.summarize(cell, usable, thresholds, 2.0)["checks"]["exploitation"])
        lost = {"queries": [*usable["queries"], {"status": "lost", "median_relative_error": None}]}
        self.assertFalse(deal.summarize(cell, lost, thresholds, 3.5)["checks"]["queries"])
        self.assertTrue(set(summary["methods"]) == set(METHODS))
        self.assertEqual(STRUCTURAL.count(summary["strongest"]), 1)

    def test_ranking_drops_options_that_raise_risk_or_do_nothing(self):
        before = scored(10)
        rows = [{"id": "a", "changes": 3, "reduction": 4, "raises_risk": False, "retained_loss": 0.2, "after": scored(6)},
                {"id": "b", "changes": 3, "reduction": 8, "raises_risk": False, "retained_loss": 0.1, "after": scored(2)},
                {"id": "c", "changes": 3, "reduction": 9, "raises_risk": True, "retained_loss": 0.0, "after": scored(1)},
                {"id": "d", "changes": 0, "reduction": 0, "raises_risk": False, "retained_loss": 0.0, "after": before},
                {"id": "e", "changes": 3, "reduction": 9, "raises_risk": False, "retained_loss": 0.0,
                 "after": scored(1, queries=("lost",))}]
        self.assertEqual(deal.rank(rows), ["b", "a", "e"])

    def test_greedy_skips_a_step_that_loses_a_query_and_stops_at_the_gate(self):
        release = snapshot([(IND, "has_job_title", "TITLE"), (IND, "has_skill", "SKILL"), (IND, "works_on_project", "P")])
        outcomes = {
            "remove-has_skill": scored(1, queries=("lost",)),
            "remove-has_job_title": scored(5),
            "remove-has_job_title+remove-works_on_project": scored(0),
        }
        calls = []

        def evaluate(_, exposure, label):
            calls.append(label)
            return outcomes.get(label, scored(9))

        chain = deal.greedy(release, {"nodes": [], "triples": []}, scored(8),
                            ["remove-has_skill", "remove-has_job_title", "remove-works_on_project"], evaluate, "mid")
        self.assertEqual(chain["selected"], ["remove-has_job_title", "remove-works_on_project"])
        self.assertEqual(chain["stop"], "technical_gate_met")
        self.assertEqual(calls[:2], ["remove-has_skill", "remove-has_job_title"])
        self.assertNotIn((IND, "works_on_project", "P"), set(map(tuple, chain["release"]["triples"])))

    def test_risk_sources_are_aggregates_without_keys(self):
        release = snapshot([(IND, "has_skill", "A"), (IND, "has_job_title", "T"), ("ANO_00002", "has_skill", "A")])
        public = snapshot([(PUB, "has_skill", "A"), (OTHER, "has_job_title", "T")])
        data = {"public_web/mid.json": public, "policy/policy.json": {"hub_fraction": 10.0},
                "source.json": {}, "evaluation/public_identity.json": [{"employee_id": "E1", "pub_id": PUB}],
                "public_web/entity_aliases.json": [{"entity_id": PUB, "alias_type": "profile_name",
                                                    "first_exposure": "low", "channel": "professional"}]}
        rows = [{"employee_id": "E1", "masked_key": IND}, {"employee_id": "E2", "masked_key": "ANO_00002"}]
        with patch.object(deal, "identity_rows", return_value=rows):
            result = deal.risk_sources(data, release, "mid", 7)
        self.assertEqual((result["subjects"], result["linked"]), (2, 1))
        self.assertEqual(result["fields"], [{"key": "has_skill", "subjects": 1}])
        self.assertEqual(result["channels"], [{"key": "professional", "subjects": 1}])
        self.assertEqual([row["key"] for row in result["anchors"]], ["A"])
        for secret in (IND, PUB, OTHER, "E1"):
            self.assertNotIn(secret, str(result))


if __name__ == "__main__":
    unittest.main()

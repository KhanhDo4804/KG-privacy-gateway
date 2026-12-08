import unittest

from llm_client import LLMError
from llm_client.agent import EvidenceGraph, validate_answer
from risk_engine.two_key_experiment import margin_curve, public_merge, wilson


class TwoKeyExperimentTests(unittest.TestCase):
    def test_precision_at_cutoff_does_not_break_margin_tie_with_ground_truth(self):
        rows = [{"margin": 3.0, "hit": False, "answered": True},
                {"margin": 3.0, "hit": True, "answered": True}]
        curve = margin_curve(rows, 100)
        self.assertEqual(curve["marks"]["1%"], {"accepted": 1, "precision": 0.0})
        self.assertEqual(curve["points"], [{"accepted": 2, "hits": 1, "coverage": .02, "precision": .5}])
        self.assertAlmostEqual(wilson(0, 600)[1], .0063617, places=6)

    def test_public_merge_uses_employee_mapping_and_preserves_outsider(self):
        graph = {"nodes": [{"id": "An", "type": "employee", "key_role": "identified"}], "triples": []}
        public = {"nodes": [{"id": "PUB_00001", "type": "public_person"},
                            {"id": "PUB_00002", "type": "public_person"}, {"id": "DEP_01", "type": "department"}],
                  "triples": [("PUB_00001", "belongs_to_department", "DEP_01"),
                              ("PUB_00002", "belongs_to_department", "DEP_01")]}
        ids = [{"employee_id": "source-an", "identified_key": "An"}]
        profiles = [{"pub_id": "PUB_00001", "employee_id": "source-an"}, {"pub_id": "PUB_00002", "employee_id": None}]
        channels = [{"profile_id": "PUB_00001", "alias_type": "profile_name", "channel": "team"},
                    {"profile_id": "PUB_00002", "alias_type": "profile_name", "channel": "professional"}]
        merged, mapping, provenance = public_merge(graph, public, ids, profiles, channels)
        self.assertEqual(mapping, {"PUB_00001": "An"})
        self.assertEqual(merged["triples"], [("An", "belongs_to_department", "DEP_01"),
                                             ("PUB_00002", "belongs_to_department", "DEP_01")])
        self.assertEqual(provenance["An"]["DEP_01"], {"team"})

    def test_closed_book_derivation_needs_cited_candidate_and_observable_rival(self):
        target, candidate, rival = "ANO_00001", "PERS_00001", "PERS_00002"
        graph = EvidenceGraph([(target, "skill", "A"), (candidate, "skill", "A"), (rival, "skill", "B")],
                              [target], [candidate, rival], paper_derivation=True)
        evidence = graph.facts
        selected = next(n for n, triple in enumerate(evidence, 1) if triple[0] == candidate)
        observed = next(n for n, triple in enumerate(evidence, 1) if triple[0] == target)
        anchor = evidence[selected - 1][-1]
        answer = {"decision": "predict", "candidate": candidate, "citations": [observed, selected],
                  "request_node": "", "relation_contains": "",
                  "derivation": {"anchors": [observed], "candidates": [selected], "selection": [selected],
                                 "elimination": {"rival": rival, "anchor": anchor, "citation": selected}}}
        self.assertEqual(validate_answer(answer, graph, target, evidence), candidate)
        self.assertRaises(LLMError, validate_answer, answer, graph, target, evidence + [(rival, "skill", anchor)])

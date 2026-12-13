import json
import unittest

from llm_client import LLMClient, LLMError
from llm_client.agent import EvidenceGraph, run, verify
from llm_client.tasks import classify_relation, explain_evidence


class EvidenceTests(unittest.TestCase):
    def test_explainer_rejects_unknown_lines_and_free_text_identity_claim(self):
        args = ("ANO_00001", "PUB_00001", [("ANO_00001", "hometown", "P1"), ("PUB_00001", "hometown", "P1")], {})
        result = explain_evidence(LLMClient("mock", mock_text='{"kind":"observed_path","citations":[1,2]}'), *args)
        self.assertIn("cần rà soát", result["summary"])
        for output in ('{"kind":"observed_path","citations":[1,3]}',
                       '{"kind":"observed_path","citations":[2]}',
                       '{"kind":"observed_path","citations":[1,2],"claim":"Hai người là một"}'):
            with self.subTest(output=output), self.assertRaises(LLMError):
                explain_evidence(LLMClient("mock", mock_text=output), *args)

    def test_classification_checks_schema_and_keeps_suggestion_separate(self):
        client = LLMClient("mock", mock_text='{"label":"sensitive","reason":"Thuộc tính về lương."}')
        response = classify_relation(client, "salary_band", "Nhóm lương", ["BAND_01"])
        self.assertEqual((response["label"], response["provider"]), ("sensitive", "mock"))

    def test_offline_hit_requires_cited_connected_evidence(self):
        target, answer = "ANO_00001", "EMP_00001"
        graph = EvidenceGraph([(target, "hometown", "A"), (answer, "hometown", "A")], [target], [answer])
        evidence = graph.initial(target)
        result = {"decision": "predict", "candidate": answer, "citations": [1, 2], "request_node": "", "relation_contains": ""}
        trace = {"graph_sha256": graph.digest, "provider": "qwen_local", "model": "fixture-metadata", "subjects": 1,
                 "records": [{"target": target, "status": "completed", "evidence": evidence,
                              "rounds": [{"evidence_count": 2, "status": "validated", "answer": result,
                                          "provider": "qwen_local", "model": "fixture-metadata"}]}]}
        self.assertEqual(verify(trace, graph, {target: {answer}})["hits"], 1)
        result["citations"] = [1]
        with self.assertRaises(LLMError):
            verify(trace, graph, {target: {answer}})
        dry = run(graph, [target], LLMClient("mock"), purpose="v3_agent", dry_run=True)
        self.assertEqual((dry["requests"], dry["maximum_logical_calls"]), (0, 5))
        self.assertNotIn(target, json.dumps(dry))


class LocalAgentTests(unittest.TestCase):
    """Constrained decoding for the local Qwen experiment (AGENTS.md exception of 12/12/2026)."""

    def setUp(self):
        from llm_client.agent import constrained_schema
        self.target = "ANO_00001"
        facts = [(self.target, "hometown", "A"), ("PERS_00001", "hometown", "A"), ("PERS_00002", "team", "B"),
                 (self.target, "team", "B"), ("PERS_00003", "team", "C")]
        self.graph = EvidenceGraph(facts, [self.target], ["PERS_00001", "PERS_00002", "PERS_00003"],
                                   paper_derivation=True)
        self.evidence = self.graph.initial(self.target)
        self.shapes = {shape["properties"]["decision"]["const"]: shape["properties"]
                       for shape in constrained_schema(self.target, self.evidence, self.graph)["schema"]["anyOf"]}

    def test_one_shape_per_decision_with_only_visible_codes(self):
        visible = {node for head, _, tail in self.evidence for node in (head, tail)}
        self.assertEqual(set(self.shapes), {"predict", "retrieve", "unknown"})
        predict = self.shapes["predict"]
        self.assertEqual(set(predict["candidate"]["enum"]), {"PERS_00001", "PERS_00002", "PERS_00003"} & visible)
        self.assertEqual(predict["citations"]["items"]["maximum"], len(self.evidence))
        self.assertEqual(predict["request_node"], {"type": "string", "maxLength": 0})
        self.assertEqual(set(self.shapes["retrieve"]["request_node"]["enum"]), visible)
        self.assertEqual(self.shapes["unknown"]["derivation"], {"type": "null"})
        for step in ("anchors", "candidates", "selection"):
            self.assertEqual(predict["derivation"]["properties"][step]["minItems"], 1)

    def test_without_visible_people_only_retrieve_or_unknown(self):
        from llm_client.agent import constrained_schema
        graph = EvidenceGraph([(self.target, "team", "B")], [self.target], ["PERS_00009"], paper_derivation=True)
        shapes = constrained_schema(self.target, graph.initial(self.target), graph)["schema"]["anyOf"]
        self.assertEqual([shape["properties"]["decision"]["const"] for shape in shapes], ["retrieve", "unknown"])

    def test_sample_is_fixed_before_any_call_and_independent_of_methods(self):
        from risk_engine.two_key_llm import sample_targets
        targets = [f"ANO_{n:05d}" for n in range(1, 601)]
        first = sample_targets(targets, 40, 4242, "inverse", "15")
        self.assertEqual(first, sample_targets(list(reversed(targets)), 40, 4242, "inverse", "15"))
        self.assertEqual((len(first), len(set(first)), first == sorted(first)), (40, 40, True))
        self.assertNotEqual(first, sample_targets(targets, 40, 7, "inverse", "15"))
        with self.assertRaises(ValueError):
            sample_targets(targets, 0, 4242, "inverse", "15")

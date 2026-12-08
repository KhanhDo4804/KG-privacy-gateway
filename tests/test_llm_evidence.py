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

"""Scoring, abstention and offline evaluation for typed release graphs."""

import copy
import json
import math
import unittest

from fb15k_demo.baselines import score_subject
from risk_engine.scoring import evaluate_predictions, paper, predict_corpus


def small_graph():
    def node(key, kind, role):
        return {"id": key, "type": kind, "key_role": role, "label": key}
    return {"triples": [("T", "sensitive", "X"), ("A", "r", "X"), ("B", "r", "X"),
                        ("T", "leaked", "Y"), ("A", "r", "Y")],
            "entities": [node("T", "employee", "masked"), *[node(k, "employee", "identified") for k in "ABC"],
                         node("X", "job_title", "value"), node("Y", "job_title", "value")],
            "subjects": [{"subject_type": "employee", "masked_key": "T"}],
            "candidates": {"employee": ["A", "B", "C"]}}


class RiskEngineScoring(unittest.TestCase):
    def test_hand_computed_scores_and_isolated_candidate(self):
        public = small_graph()
        predictions, all_scores = predict_corpus(public, 4242, "test")
        scores = all_scores["T"]
        self.assertEqual(scores["common_neighbors"]["A"], 2)
        self.assertEqual(scores["common_neighbors"]["B"], 1)
        self.assertAlmostEqual(scores["resource_allocation"]["A"], 1 / 3 + 1 / 2)
        self.assertAlmostEqual(scores["adamic_adar"]["A"], 1 / math.log(3) + 1 / math.log(2))
        self.assertAlmostEqual(scores["weighted_anchor"]["A"], math.log(3) * (1 / math.log(3) + 1 / math.log(2)))
        self.assertEqual(scores["jaccard"]["A"], 1)
        self.assertEqual(scores["jaccard"]["B"], .5)
        self.assertEqual(scores["ppr_pagerank"]["C"], 0)
        methods = predictions[0]["methods"]
        self.assertAlmostEqual(methods["resource_allocation"]["score_margin"], .5)
        self.assertEqual(methods["resource_allocation"]["prediction"], "A")
        self.assertIsNone(methods["relation_path"]["prediction"])
        self.assertEqual(methods["random_global"]["population"], 3)
        self.assertEqual(methods["random_2hop"]["population"], 2)
        self.assertIsNone(methods["random_global"]["score_margin"])

    def test_adapter_matches_original_paper_formulas_after_renaming(self):
        public = small_graph()
        _, scores = predict_corpus(public, 4242, "test")
        renamed = {"A": "IND_00001", "B": "IND_00002", "C": "IND_00003"}
        triples = [(renamed.get(h, h), r, renamed.get(t, t)) for h, r, t in public["triples"]]
        original = paper().build_graph_structures(triples)
        expected = score_subject(original, "T", paper())
        for method in expected:
            for candidate in "AB":
                with self.subTest(method=method, candidate=candidate):
                    self.assertAlmostEqual(scores["T"][method].get(candidate, 0), expected[method].get(renamed[candidate], 0), places=6)

    def test_ties_abstain_and_no_answer_yields_null_precision(self):
        public = small_graph()
        public["triples"] = [row for row in public["triples"] if "Y" not in row]
        predictions, scores = predict_corpus(public, 4242, "test")
        self.assertIsNone(predictions[0]["methods"]["common_neighbors"]["prediction"])
        private, metrics = evaluate_predictions(predictions, scores, public["candidates"],
                                                [{"subject_type": "employee", "masked_key": "T", "identified_key": "A"}])
        metric = metrics["employee"]["methods"]["common_neighbors"]
        self.assertEqual((metric["hits"], metric["coverage"], metric["rho"]), (0, 0, 0))
        self.assertIsNone(metric["precision"])

    def test_evaluation_does_not_mutate_predictions_or_use_truth_for_ranking(self):
        public = small_graph()
        predictions, scores = predict_corpus(public, 4242, "test")
        before = copy.deepcopy(predictions)
        for truth in ("A", "B"):
            private, metrics = evaluate_predictions(predictions, scores, public["candidates"],
                                                    [{"subject_type": "employee", "masked_key": "T", "identified_key": truth}])
            self.assertEqual(predictions, before)
            self.assertEqual(metrics["employee"]["methods"]["common_neighbors"]["hits"], int(truth == "A"))
        self.assertNotIn('"truth"', json.dumps(predictions))
        self.assertNotIn('"evaluation"', json.dumps(predictions))

    def test_candidates_cannot_cross_types(self):
        public = small_graph()
        public["entities"][1]["type"] = "contract"
        with self.assertRaises(ValueError):
            predict_corpus(public, 4242, "test")

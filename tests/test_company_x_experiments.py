from __future__ import annotations

import copy
import json
import math
from pathlib import Path
import tempfile
import unittest

from company_x.generator import load_config, generate_tables, generate_source
from company_x.projection import project_tables
from company_x.graph import build_graph, verify_graph
from company_x.corpora import CORPUS_IDS, make_corpora, prepare_corpora, verify_corpora
from company_x.scoring import build_structures, predict_corpus, evaluate_predictions, paper
from company_x.attacks import run_attacks, verify_attacks
from fb15k_demo.baselines import score_subject, METHODS


class CompanyMoveRules(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = load_config()
        cls.base = project_tables(generate_tables(cls.config), cls.config)
        cls.results = make_corpora(cls.base, cls.base["answer_keys"], cls.config)

    def test_exact_quotas_and_no_copy_or_sensitive_changes(self):
        expected = {"00": 0, "05": 73, "10": 147, "15": 220, "15_nested": 220, "systematic_project": 339}
        sensitive = {row["predicate"] for row in self.config["sensitive_relations"]}
        original = set(self.base["triples"])
        for rate, result in self.results.items():
            with self.subTest(rate=rate):
                after = set(result["triples"])
                before_moved = {tuple(row["before_triple"]) for row in result["events"]}
                after_moved = {tuple(row["after_triple"]) for row in result["events"]}
                self.assertEqual(len(result["events"]), expected[rate])
                self.assertEqual(len(after), len(original))
                self.assertEqual(after, (original - before_moved) | after_moved)
                self.assertFalse(after & before_moved)
                self.assertEqual({t for t in original if t[1] in sensitive}, {t for t in after if t[1] in sensitive})
                for event in result["events"]:
                    self.assertEqual(event["before_triple"][1:], event["after_triple"][1:])
                    self.assertNotEqual(event["before_triple"][0], event["after_triple"][0])
        self.assertEqual(self.results["05"]["summary"]["by_subject_type"]["employee"]["moved_triples"], 58)
        self.assertEqual(self.results["05"]["summary"]["by_subject_type"]["contract"]["moved_triples"], 15)

    def test_nested_retains_exact_edges_not_just_move_count(self):
        ten = {tuple(row["before_triple"]): tuple(row["after_triple"]) for row in self.results["10"]["events"]}
        nested = {tuple(row["before_triple"]): tuple(row["after_triple"]) for row in self.results["15_nested"]["events"]}
        self.assertTrue(ten.keys() < nested.keys())
        self.assertTrue(all(nested[before] == after for before, after in ten.items()))

    def test_systematic_changes_only_project_membership(self):
        events = self.results["systematic_project"]["events"]
        self.assertTrue(all(row["subject_type"] == "employee" and row["reason"] == "systematic"
                            and row["before_triple"][1] == "works_on_project" for row in events))
        self.assertEqual(len(events), sum(t[1] == "works_on_project" for t in self.base["triples"]))

    def test_seeded_draw_is_independent_of_input_row_order(self):
        reversed_base = copy.deepcopy(self.base)
        reversed_base["triples"].reverse()
        actual = make_corpora(reversed_base, reversed_base["answer_keys"], self.config)
        for rate in CORPUS_IDS:
            self.assertEqual(actual[rate]["events"], self.results[rate]["events"])
            self.assertEqual(set(actual[rate]["triples"]), set(self.results[rate]["triples"]))

    def test_changed_seed_changes_draw_without_changing_quota(self):
        config = copy.deepcopy(self.config)
        config["seed"] += 1
        changed = make_corpora(self.base, self.base["answer_keys"], config)
        self.assertNotEqual(changed["10"]["events"], self.results["10"]["events"])
        self.assertEqual(len(changed["10"]["events"]), len(self.results["10"]["events"]))


def small_graph():
    def node(key, kind, role):
        return {"id": key, "type": kind, "key_role": role, "label": key}
    return {"triples": [("T", "sensitive", "X"), ("A", "r", "X"), ("B", "r", "X"),
                        ("T", "leaked", "Y"), ("A", "r", "Y")],
            "entities": [node("T", "employee", "masked"), *[node(k, "employee", "identified") for k in "ABC"],
                         node("X", "job_title", "value"), node("Y", "job_title", "value")],
            "subjects": [{"subject_type": "employee", "masked_key": "T"}],
            "candidates": {"employee": ["A", "B", "C"]}}


class CompanyAttackRules(unittest.TestCase):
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


class CompanyExperimentFiles(unittest.TestCase):
    def test_full_pipeline_reproducibility_integrity_and_private_boundary(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source, demo = root / "private", root / "demo"
            generate_source(output_root=source)
            build_graph(source_root=source, demo_root=demo)
            original = {p.relative_to(demo): p.read_bytes() for p in demo.rglob("*") if p.is_file()}
            moves = prepare_corpora(source, demo)
            attacks = run_attacks(source, demo)
            checked = verify_graph(source, demo)
            self.assertEqual(checked["extensions"]["attacks"]["methods_complete"], 9)
            for relative, raw in original.items():
                self.assertEqual((demo / relative).read_bytes(), raw)
            for rate in CORPUS_IDS:
                rows = [json.loads(line) for line in (demo / f"corpora/{rate}/attacks.jsonl").read_text(encoding="utf-8").splitlines()]
                self.assertEqual(len(rows), 300)
                for row in rows:
                    self.assertEqual(set(row), {"corpus", "target", "subject_type", "methods"})
                    self.assertEqual(set(row["methods"]), set(METHODS))
                    self.assertNotIn("evaluation", json.dumps(row))
            before = {p.relative_to(demo): p.read_bytes() for p in demo.rglob("*") if p.is_file()}
            self.assertEqual(prepare_corpora(source, demo), moves)
            self.assertEqual(run_attacks(source, demo), attacks)
            self.assertEqual(before, {p.relative_to(demo): p.read_bytes() for p in demo.rglob("*") if p.is_file()})
            cache = demo / "corpora/15/attacks.jsonl"
            cache.write_bytes(cache.read_bytes() + b"{}\n")
            edited = cache.read_bytes()
            with self.assertRaises(ValueError):
                verify_attacks(source, demo)
            with self.assertRaises(ValueError):
                run_attacks(source, demo)
            self.assertEqual(cache.read_bytes(), edited)
            # Restore only this test-owned file, then check a damaged MOVE graph.
            cache.write_bytes(before[Path("corpora/15/attacks.jsonl")])
            graph = demo / "corpora/10/triples.tsv"
            graph.write_bytes(graph.read_bytes() + b"x\tsame_as\ty\n")
            with self.assertRaises(ValueError):
                verify_corpora(source, demo)


if __name__ == "__main__":
    unittest.main()

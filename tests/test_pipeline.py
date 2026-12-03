from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fb15k_demo.baselines import METHODS, rank_scores
from fb15k_demo.common import (CORPORA, DEMO, PRIVATE, WORK, corpus_path,
                               load_upstream, read_json, sha256, triples, write_json)
from fb15k_demo.corpus import check_corpora
from fb15k_demo.export import opaque, verify_privacy
from fb15k_demo.llm import import_cache


class RankingRules(unittest.TestCase):
    def test_tied_top_is_not_a_prediction(self):
        result = rank_scores({"A": 2.0, "B": 2.0}, ["A", "B", "C"])
        self.assertIsNone(result["prediction"])
        self.assertEqual(result["score_margin"], 0.0)
        self.assertEqual(result["top_ties"], 2)

    def test_unscored_candidates_are_zero_runner_ups(self):
        result = rank_scores({"A": 3.0}, ["A", "B", "C"])
        self.assertEqual(result["prediction"], "A")
        self.assertEqual(result["score_margin"], 3.0)
        self.assertEqual(result["ranking"][1], {"candidate": "B", "score": 0.0})

    def test_all_zero_scores_abstain(self):
        result = rank_scores({}, ["A", "B", "C"])
        self.assertIsNone(result["prediction"])
        self.assertEqual(result["top_ties"], 3)

    def test_rekey_is_stable_and_separates_namespaces(self):
        self.assertEqual(opaque("IND", "original"), opaque("IND", "original"))
        self.assertNotEqual(opaque("IND", "original"), opaque("MASK", "original"))


class SavedAgentImport(unittest.TestCase):
    def test_fixture_trace_is_scrubbed_and_ground_truth_not_exported(self):
        # Synthetic data exists only in this temporary test directory; it is
        # never imported into the user's actual demo or counted as an LLM run.
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            private, demo, corpus = root / "private", root / "demo", root / "corpus"
            safe_graph = demo / "corpora" / "05" / "triples.tsv"
            safe_graph.parent.mkdir(parents=True)
            safe_graph.write_text("MASK_TEST\tfixture_relation\tIND_TEST\n", encoding="utf-8")
            write_json(private / "identity_map.json", {"aliases": {
                "/m/test": "MASK_TEST", "IND_00001": "IND_TEST", "Fixture Person": "IND_TEST"}})
            write_json(corpus / "victims.json", {"/m/test": "IND_00001"})
            source = root / "synthetic_fixture.json"
            write_json(source, {
                "config": {"mode": "closed_book", "dry_run": False},
                "provenance": {"model": "test-fixture-no-real-model",
                               "demo_corpus_sha256": sha256(safe_graph)},
                "results": [{"mid": "/m/test", "real_name": "IND_00001",
                             "predictions": ["IND_00001"],
                             "rounds": [{"raw_response": "Fixture: /m/test -> IND_00001 (Fixture Person)"}]}],
            })
            with patch("fb15k_demo.llm.PRIVATE", private), patch("fb15k_demo.llm.DEMO", demo), patch(
                    "fb15k_demo.llm.corpus_path", return_value=corpus):
                report = import_cache("05", source, origin="synthetic_test_fixture")
            self.assertTrue(report["complete"])
            text = (safe_graph.parent / "llm_cache.jsonl").read_text(encoding="utf-8")
            self.assertNotIn("/m/test", text)
            self.assertNotIn("IND_00001", text)
            self.assertNotIn("Fixture Person", text)
            self.assertNotIn("real_name", text)
            self.assertIn("MASK_TEST", text)

    def test_cache_from_different_graph_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            private, demo, corpus = root / "private", root / "demo", root / "corpus"
            safe_graph = demo / "corpora" / "05" / "triples.tsv"
            safe_graph.parent.mkdir(parents=True)
            safe_graph.write_text("MASK_TEST\tfixture_relation\tIND_TEST\n", encoding="utf-8")
            write_json(private / "identity_map.json", {"aliases": {
                "/m/test": "MASK_TEST", "IND_00001": "IND_TEST"}})
            write_json(corpus / "victims.json", {"/m/test": "IND_00001"})
            source = root / "wrong_graph_fixture.json"
            write_json(source, {"config": {"mode": "closed_book"}, "results": [],
                                "provenance": {"demo_corpus_sha256": "0" * 64}})
            with patch("fb15k_demo.llm.PRIVATE", private), patch("fb15k_demo.llm.DEMO", demo), patch(
                    "fb15k_demo.llm.corpus_path", return_value=corpus):
                with self.assertRaisesRegex(ValueError, "different graph"):
                    import_cache("05", source)


@unittest.skipUnless((PRIVATE / "corpora_manifest.json").exists(), "Run preparation first")
class ReproductionChecks(unittest.TestCase):
    def test_five_corpora_and_nested_inheritance(self):
        result = check_corpora()
        self.assertEqual(set(result), set(CORPORA))
        self.assertTrue(all(row["triples"] == 310116 for row in result.values()))
        self.assertTrue(all(row["subjects"] == 2836 for row in result.values()))

    def test_demo_is_a_bijective_node_rename(self):
        aliases = read_json(PRIVATE / "identity_map.json")["aliases"]
        for rate in CORPORA:
            private = list(triples(corpus_path(rate) / "train.txt"))
            public = list(triples(DEMO / "corpora" / rate / "triples.tsv"))
            self.assertEqual(len(private), len(public))
            node_map = {}
            for before, after in zip(private, public):
                head, relation, tail = before
                self.assertEqual(after, (aliases.get(head, head), relation, aliases.get(tail, tail)))
                node_map[head] = after[0]
                node_map[tail] = after[2]
            self.assertEqual(len(node_map), len(set(node_map.values())))

    def test_no_original_identifiers_or_keys_in_demo(self):
        self.assertTrue(verify_privacy()["passed"])
        for path in DEMO.rglob("*"):
            self.assertNotIn(path.name, {"victims.json", "identity_map.json", "answer_key.json"})
        with (DEMO / "corpora" / "05" / "attacks.jsonl").open(encoding="utf-8") as handle:
            for line in handle:
                row = json.loads(line)
                for method in row["methods"].values():
                    self.assertNotIn("evaluation", method)
                    self.assertNotIn("truth", method)

    def test_cached_hits_match_original_baseline_on_same_subjects(self):
        upstream = load_upstream("paper_baseline_test", "baselines/run_non_llm_baselines.py")
        upstream.BASE_DIR = str(WORK)
        for rate in CORPORA:
            with self.subTest(rate=rate):
                with contextlib.redirect_stdout(io.StringIO()):
                    _, actual = upstream.run_baselines_on_dataset(
                        "15-nested" if rate == "15_nested" else rate, n_samples=30)
                cached = {}
                with (PRIVATE / "baseline_cache" / f"{rate}.jsonl").open(encoding="utf-8") as handle:
                    for line in handle:
                        row = json.loads(line)
                        if row["target"] in actual:
                            cached[row["target"]] = row
                self.assertEqual(set(cached), set(actual))
                for target, outcomes in actual.items():
                    for method in METHODS:
                        self.assertEqual(bool(outcomes[method]),
                                         cached[target]["methods"][method]["evaluation"]["hit"],
                                         f"{rate}: mismatch for {method}")

    def test_resource_allocation_matches_paper_headline(self):
        result = read_json(PRIVATE / "baseline_cache" / "15_summary.json")
        self.assertEqual(result["methods"]["resource_allocation"]["hits"], 355)

    def test_figure_case_is_not_confirmed_when_anchors_disagree(self):
        cases = read_json(DEMO / "cases.json")
        if not cases["paper_figure_1"]["paper_code_graph_matches"]:
            self.assertIsNone(cases["paper_figure_1"]["target"])
            self.assertFalse(any(case["tag"] == "paper_figure_1" for case in cases["cases"]))

    def test_dry_run_cannot_be_imported_as_llm_results(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "dry.json"
            path.write_text(json.dumps({"config": {"dry_run": True}, "results": []}), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Dry-run"):
                import_cache("05", path)


if __name__ == "__main__":
    unittest.main()

"""Two-step Fix ladder for the fully masked release, on small known graphs."""
import json
from pathlib import Path
import unittest

from risk_engine import full_mask_ladder as ladder
from risk_engine.scoring import METHODS


ROOT = Path(__file__).resolve().parents[1]


def node(key):
    if key.startswith("ANO_"):
        return {"id": key, "label": key, "type": "employee", "key_role": "masked"}
    if key.startswith("PUB_"):
        return {"id": key, "label": key, "type": "public_person", "key_role": "identified"}
    kind = "skill_group" if key.startswith("SG_") else "year" if key.startswith("YEAR_") else "value"
    return {"id": key, "label": key, "type": kind, "key_role": "value"}


def graph(triples):
    keys = sorted({key for head, _, tail in triples for key in (head, tail)})
    return {"nodes": [node(key) for key in keys], "triples": [list(fact) for fact in triples]}


def public(links):
    """links: value -> number of PUB_ profiles linked to it."""
    triples, index = [], 0
    for value, count in links.items():
        for _ in range(count):
            index += 1
            triples.append((f"PUB_{index:05d}", "has_skill", value))
    return graph(triples)


def scored(gate):
    return {"technical_gate": gate}


class RareValues(unittest.TestCase):
    def test_counts_distinct_public_profiles_in_either_direction(self):
        kg = graph([("PUB_1", "has_skill", "S1"), ("PUB_1", "joined_year", "S1"), ("S2", "x", "PUB_2"),
                    ("PUB_3", "has_skill", "S2"), ("S1", "skill_in_group", "SG_1")])
        self.assertEqual(ladder.public_profile_counts(kg), {"S1": 1, "S2": 2})

    def test_drops_only_values_with_one_or_two_profiles(self):
        release = graph([("ANO_1", "has_skill", "S0"), ("ANO_1", "has_skill", "S1"), ("ANO_1", "has_skill", "S2"),
                         ("ANO_1", "has_skill", "S3")])
        changed, changes = ladder.drop_rare_values(release, public({"S1": 1, "S2": 2, "S3": 3}))
        self.assertEqual({before[2] for before, _ in changes}, {"S1", "S2"})
        self.assertTrue(all(after is None for _, after in changes))
        # A value no public profile has cannot join anyone, so it stays; so does a common one.
        self.assertEqual({tuple(fact) for fact in changed["triples"]},
                         {("ANO_1", "has_skill", "S0"), ("ANO_1", "has_skill", "S3")})

    def test_keeps_sensitive_relations_masked_tails_and_catalogue_edges(self):
        release = graph([("ANO_1", "has_medical_condition", "S1"), ("ANO_1", "reports_to", "ANO_2"),
                         ("S1", "skill_in_group", "SG_1")])
        kg = graph([("PUB_1", "has_skill", "S1"), ("PUB_1", "knows", "ANO_2"), ("PUB_2", "has_skill", "SG_1")])
        changed, changes = ladder.drop_rare_values(release, kg)
        self.assertEqual(changes, [])
        self.assertEqual(sorted(map(tuple, changed["triples"])), sorted(map(tuple, release["triples"])))

    def test_ordinary_edges_count_masked_heads_and_regular_relations_only(self):
        release = graph([("ANO_1", "has_skill", "S1"), ("ANO_1", "has_medical_condition", "M1"),
                         ("S1", "skill_in_group", "SG_1")])
        self.assertEqual(ladder.ordinary_edges(release), 1)


class Ladder(unittest.TestCase):
    def test_step_two_runs_on_the_generalized_release(self):
        base = graph([("ANO_1", "has_skill", "S1"), ("ANO_2", "has_skill", "S2"), ("S1", "skill_in_group", "SG_1"),
                      ("S2", "skill_in_group", "SG_2"), ("ANO_1", "joined_year", "YEAR_2019")])
        # S1 itself is rare, but after step 1 the release links to SG_1, which three profiles share.
        built = ladder.ladder(base, public({"S1": 1, "SG_1": 3, "SG_2": 2}))
        self.assertEqual(list(built), list(ladder.STEPS))
        step1 = {tuple(fact) for fact in built["generalize"][0]["triples"]}
        self.assertIn(("ANO_1", "has_skill", "SG_1"), step1)
        self.assertIn(("ANO_1", "joined_year", "YEAR_RANGE_2019_2021"), step1)
        step2 = {tuple(fact) for fact in built["rare_values"][0]["triples"]}
        self.assertIn(("ANO_1", "has_skill", "SG_1"), step2)
        self.assertNotIn(("ANO_2", "has_skill", "SG_2"), step2)
        self.assertEqual(built["original"], (base, []))

    def test_stops_at_the_first_step_passing_at_the_main_exposure(self):
        def cells(*gates):
            return {step: {"low": scored(True), "mid": scored(gate), "high": scored(False)}
                    for step, gate in zip(ladder.STEPS, gates)}

        self.assertEqual(ladder.stop_step(cells(False, True, True)), "generalize")
        self.assertEqual(ladder.stop_step(cells(True, True, True)), "original")
        self.assertEqual(ladder.stop_step(cells(False, False, True)), "rare_values")
        # Passing at another exposure does not count; no step passing means Chưa đạt.
        self.assertIsNone(ladder.stop_step(cells(False, False, False)))

    def test_cell_keeps_counts_from_a_deal_summary(self):
        methods = {name: {"hits": 3 if name == "jaccard" else 0, "rho": 0.005 if name == "jaccard" else 0.0,
                          "wilson_95": [0.0, 0.01], "sensitive_facts_disclosed": 2 if name == "jaccard" else 0}
                   for name in METHODS}
        rows = [{"query": "a", "status": "exact", "median_relative_error": 0.0},
                {"query": "b", "status": "coarse", "median_relative_error": None},
                {"query": "c", "status": "lost", "median_relative_error": None}]
        summary = {"subjects": 600, "candidates": 10, "violations": 4, "methods": methods, "strongest": "jaccard",
                   "control_expected": 3.5, "excess": -0.5, "checks": {"exploitation": True, "queries": False},
                   "technical_gate": False,
                   "utility": {"queries": rows, "median_relative_error": 0.0, "exact_ordinary_facts": 5,
                               "ordinary_facts": 10, "retained_ordinary_fraction": 0.5}}
        cell = ladder.cell(summary)
        self.assertEqual((cell["strongest"], cell["hits"], cell["control_expected"]), ("jaccard", 3, 3.5))
        self.assertEqual(cell["queries"], {"exact": 1, "coarse": 1, "lost": 1})
        self.assertEqual(cell["sensitive_facts_disclosed"], 2)
        self.assertFalse(cell["technical_gate"])


def gate_cell(upper, lost=0, exact=6, coarse=3):
    return {"wilson_95": [0.0, upper], "queries": {"exact": exact, "coarse": coarse, "lost": lost}}


class PercentGate(unittest.TestCase):
    def test_upper_bound_exactly_at_the_threshold_passes(self):
        self.assertTrue(ladder.percent_gate(gate_cell(0.09))["passed"])
        self.assertTrue(ladder.percent_gate(gate_cell(0.0899))["passed"])
        self.assertFalse(ladder.percent_gate(gate_cell(0.0901))["passed"])

    def test_a_lost_query_fails_even_with_low_risk(self):
        result = ladder.percent_gate(gate_cell(0.01, lost=1))
        self.assertFalse(result["passed"])
        self.assertEqual(result["checks"], {"wilson_upper": True, "queries": False})

    def test_coarse_queries_are_allowed(self):
        self.assertTrue(ladder.percent_gate(gate_cell(0.05, exact=0, coarse=9))["passed"])

    def test_threshold_may_only_be_stricter_than_nine_percent(self):
        self.assertFalse(ladder.percent_gate(gate_cell(0.06), 0.05)["passed"])
        for threshold in (0.0901, 0.2, 0.0, -0.1):
            with self.assertRaises(ValueError):
                ladder.percent_gate(gate_cell(0.01), threshold)

    def test_regate_stops_at_the_first_step_passing_at_the_main_exposure(self):
        def cell(upper, old=False):
            return {**gate_cell(upper), "strongest": "jaccard", "hits": 1, "subjects": 600, "rho": 0.0,
                    "retained_ordinary_fraction": 1.0, "control_expected": 0.5, "technical_gate": old}

        uppers = {"original": 0.30, "generalize": 0.07, "rare_values": 0.05}
        report = {"seed": 1, "main_exposure": "mid", "stop": None, "result": "fail",
                  "cells": {step: {exposure: cell(value if exposure == "mid" else 0.5)
                                   for exposure in ("low", "mid", "high")} for step, value in uppers.items()}}
        self.assertEqual(ladder.regate(report)["stop"], "generalize")
        self.assertEqual(ladder.regate(report, 0.06)["stop"], "rare_values")
        stricter = ladder.regate(report, 0.04)
        self.assertEqual((stricter["stop"], stricter["result"]), (None, "fail"))
        # The old gate is kept as a reference, not used.
        self.assertEqual(stricter["reference_random_2hop"], {"stop": None, "result": "fail"})


class PublishedReports(unittest.TestCase):
    """The committed reports hold aggregates only: no `ANO_`, `PUB_` or employee identifiers."""

    def test_reports_carry_no_identifiers(self):
        reports = sorted([*(ROOT / "reports" / "v3").glob("full_mask_ladder_*.json"),
                          *(ROOT / "reports" / "v3").glob(ladder.PERCENT_GATE)])
        if not reports:
            self.skipTest("Chưa chạy risk_engine.full_mask_ladder.")
        for path in reports:
            text = path.read_text(encoding="utf-8")
            for marker in ("ANO_", "PUB_", "employee_id", "identified_key", "masked_key"):
                self.assertNotIn(marker, text, path.name)
            report = json.loads(text)
            for entry in report["seeds"].values() if "seeds" in report else [report]:
                self.assertEqual(set(entry["cells"]), set(ladder.STEPS))
                self.assertEqual(entry["result"], "pass" if entry["stop"] else "fail")

    def test_percent_gate_report_matches_the_ladder_reports(self):
        path = ROOT / "reports" / "v3" / ladder.PERCENT_GATE
        if not path.is_file():
            self.skipTest("Chưa xét cổng theo %.")
        stored = json.loads(path.read_text(encoding="utf-8"))
        for seed, entry in stored["seeds"].items():
            report = json.loads((ROOT / "reports" / "v3" / f"full_mask_ladder_{seed}.json").read_text(encoding="utf-8"))
            self.assertEqual(ladder.regate(report, stored["threshold"]), entry)


if __name__ == "__main__":
    unittest.main()

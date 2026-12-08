"""Small known graphs for the R8 path, score and intervention contracts."""
import math
import unittest

from risk_engine.ablation import Intervention, apply_intervention, greedy, measure, rank_proposals
from risk_engine.experiment import assess
from risk_engine.risk_sources import attribute_paths, paths_to_public, score_parts
from risk_engine.scoring import build_structures, paper
from risk_engine.v3 import AssessmentGraph
from fb15k_demo.baselines import score_subject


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
            kind, role = ("project" if node == "PROJECT" else "value"), "value"
        nodes.append({"id": node, "label": node, "type": kind, "key_role": role})
    return {"nodes": nodes, "triples": triples}


class RiskSources(unittest.TestCase):
    def test_all_paths_deduplicate_people_in_each_source(self):
        release = snapshot([(IND, "has_skill", "A"), (IND, "graduated_from", "A"), (IND, "works_on_project", "PROJECT")])
        public = snapshot([(PUB, "has_skill", "A"), (OTHER, "has_skill", "A"),
                           ("PROJECT", "project_for_client", "CLIENT"), (PUB, "context", "CLIENT")])
        graph = AssessmentGraph(release, public, 10.0)
        self.assertEqual(set(paths_to_public(graph, IND, {PUB})), {
            (IND, "A", PUB), (IND, "PROJECT", "CLIENT", PUB),
        })
        trace = []
        result = attribute_paths(graph, {IND: {PUB}}, {PUB: "professional"}, trace.append)
        self.assertEqual((result["strict"], result["informative"]), (1, 1))
        self.assertEqual(result["channels"], [{"key": "professional", "subjects": 1, "fraction": 1.0}])
        self.assertEqual(len(trace), 2)
        self.assertEqual({row["key"]: row["subjects"] for row in result["attributes"]},
                         {"has_skill": 1, "graduated_from": 1, "works_on_project": 1})
        self.assertEqual({row["key"]: row["degree"] for row in result["anchors"]}, {"A": 3, "CLIENT": 2, "PROJECT": 2})
        self.assertNotIn(IND, str(result))
        self.assertNotIn(PUB, str(result))

    def test_contributions_partition_the_actual_method_scores(self):
        shared = [("hometown", "PROV"), ("graduated_from", "SCHOOL"), ("joined_year", "YEAR_2021")]
        release = snapshot([(IND, relation, node) for relation, node in shared])
        public = snapshot([(PUB, relation, node) for relation, node in shared])
        graph = AssessmentGraph(release, public, 10.0)
        structures = build_structures(graph.paper_input())["person"]
        scores = score_subject(structures, IND, paper())
        scores["qi_match"] = graph.qi_scores(IND)
        scores["khop_path"] = graph.khop_scores(IND, 2)[2]
        for method in ("resource_allocation", "adamic_adar", "jaccard", "khop_path", "qi_match"):
            anchors, relations = score_parts(graph, IND, PUB, method)
            with self.subTest(method=method):
                self.assertEqual(set(anchors), {node for _, node in shared})
                self.assertTrue(math.isclose(sum(anchors.values()), scores[method][PUB]))
                self.assertTrue(math.isclose(sum(relations.values()), scores[method][PUB]))

    def test_ablation_and_greedy_on_a_known_path(self):
        release = snapshot([(IND, "works_on_project", "PROJECT"), (IND, "salary_band", "BAND_1")])
        public = snapshot([(PUB, "works_on_project", "PROJECT")])
        options = [Intervention("remove-works_on_project", "suppress", "works_on_project"),
                   Intervention("shared-projects", "rekey")]
        policy = {"hub_fraction": 10.0, "relation_labels": {"salary_band": "sensitive"},
                  "release_gate": {"max_informative_violations": 0, "minimum_anonymity_size": 1,
                                   "minimum_retained_ordinary_fraction": 0.0, "max_median_relative_error": 1}}

        def evaluation(current):
            retained = float((IND, "works_on_project", "PROJECT") in current["triples"])
            metrics, rows = assess(current, public, seed=7, level="L3", exposure="mid", ks=(2,), policy=policy,
                                   release_ids=[{"employee_id": "internal", "masked_key": IND}],
                                   public_ids=[{"employee_id": "internal", "pub_id": PUB}],
                                   utility_result={"retained_ordinary_fraction": retained, "median_relative_error": 0,
                                                   "queries": []})
            return metrics[0], rows

        before, _ = evaluation(release)
        ablation = measure(release, public, before, options, evaluation)
        self.assertEqual([row["delta"]["informative"] for row in ablation], [-1, -1])
        self.assertEqual(ablation[0]["delta"]["rho"]["resource_allocation"], -1)
        self.assertEqual(ablation[0]["delta"]["sensitive_linkage"]["resource_allocation"], -1)
        ranked = rank_proposals(ablation, {"works_on_project"})
        self.assertEqual([row["id"] for row in ranked], ["shared-projects"])
        changed, selected, stop = greedy(release, public, before, ranked, evaluation, policy)
        self.assertEqual(selected, ["shared-projects"])
        self.assertEqual(stop, "no_further_improvement")
        self.assertTrue(any(tail.startswith("PRIVATE_ANCHOR_") for _, _, tail in changed["triples"]))
        self.assertIn((IND, "salary_band", "BAND_1"), changed["triples"])

    def test_year_bands_and_policy_filtering(self):
        release = snapshot([(IND, "joined_year", "YEAR_2023"), (IND, "salary_band", "BAND_1")])
        revised, _ = apply_intervention(release, snapshot([]), Intervention("generalize-joined_year", "generalize", "joined_year"))
        self.assertIn((IND, "joined_year", "YEAR_RANGE_2022_2024"), revised["triples"])
        rows = [{"id": key, "strategy": strategy, "relation": relation, "changes": 2,
                 "delta": {"informative": -10, "informative_fraction": -.1, "retained": -.05}}
                for key, strategy, relation in (("remove-year", "suppress", "joined_year"),
                                                ("generalize-year", "generalize", "joined_year"),
                                                ("rare-anchors", "suppress", None),
                                                ("fix-hometown", "relabel", "hometown"))]
        self.assertEqual({row["id"] for row in rank_proposals(rows, {"joined_year"})},
                         {"generalize-year", "rare-anchors", "fix-hometown"})

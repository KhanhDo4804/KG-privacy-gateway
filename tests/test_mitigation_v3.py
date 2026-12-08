import unittest

from risk_engine.mitigation import apply_changes, apply_policy, propose, release_gate


class Mitigation(unittest.TestCase):
    def setUp(self):
        self.masked, self.identified, self.anchor = "ANO_00001", "PUB_00001", "SKILL_01"
        self.fact = (self.masked, "has_skill", self.anchor)
        self.nodes = [
            {"id": key, "label": key, "type": "fixture", "key_role": role}
            for key, role in ((self.masked, "masked"),
                              (self.anchor, "value"), ("GROUP_01", "value"), ("BAND_01", "value"))
        ]
        self.release = {"nodes": self.nodes, "triples": [self.fact,
                        (self.anchor, "skill_in_group", "GROUP_01"), (self.masked, "salary_band", "BAND_01")]}
        self.public = {"nodes": [self.nodes[1], {"id": self.identified, "label": self.identified,
                                                "type": "fixture", "key_role": "identified"}],
                       "triples": [(self.identified, "has_skill", self.anchor)]}
        self.policy = {"hub_fraction": .05, "release_gate": {"max_informative_violations": 0,
                       "minimum_anonymity_size": 5, "minimum_retained_ordinary_fraction": .85,
                       "max_median_relative_error": .2}}
        self.identities = [{"employee_id": "SOURCE_01", "masked_key": self.masked}]
        self.data = {"policy/policy.json": self.policy, "evaluation/public_identity.json": [
            {"pub_id": self.identified, "employee_id": "SOURCE_01"}],
            "evaluation/label_errors.json": [{"corpus": "L2_plus_hometown", "relation": "has_skill"}]}

    def test_each_strategy_applies_after_the_proposal(self):
        scope = {"level": "L2_plus_hometown", "exposure": "mid", "k": 2}
        expected = {"relabel": None, "generalize": "GROUP_01", "rekey": "REKEY_", "suppress": None}
        for key, expectation in expected.items():
            with self.subTest(strategy=key):
                result = propose(self.data, self.release, self.public, scope, key, {"has_skill": "regular"}, self.identities)
                after = next(change["after"] for change in result["changes"] if change["before"] == self.fact)
                if expectation:
                    self.assertTrue(after[2].startswith(expectation))
                else:
                    self.assertIsNone(after)
                changed = apply_changes(self.release, result["changes"], result["nodes"])
                self.assertIn(self.fact, self.release["triples"])
                self.assertNotIn(self.fact, changed["triples"])
                self.assertIn((self.masked, "salary_band", "BAND_01"), changed["triples"])
                if key == "rekey":
                    self.assertNotIn(self.anchor, {node["id"] for node in changed["nodes"]})
                    self.assertIn((after[2], "skill_in_group", "GROUP_01"), changed["triples"])

    def test_release_gate_requires_all_conditions_including_anonymity(self):
        metrics = {"violations": {"informative": {"count": 0}}, "utility": {
            "retained_ordinary_fraction": .95, "median_relative_error": .05}}
        self.assertTrue(release_gate(metrics, [{"anonymity_size": 5}], self.policy)["passed"])
        blocked = release_gate(metrics, [{"anonymity_size": 4}], self.policy)
        self.assertFalse(blocked["passed"])
        self.assertFalse(blocked["checks"]["anonymity"])

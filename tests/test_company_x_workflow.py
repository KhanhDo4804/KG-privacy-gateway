"""Business invariants and release boundaries for the optional workflow profile.

These checks deliberately do not require attack success to increase: the added
facts must be valid independently of the resulting re-identification scores.
"""
from __future__ import annotations

from collections import Counter, defaultdict
import copy
from decimal import Decimal, ROUND_HALF_UP
import json
from pathlib import Path
import tempfile
import unittest

from company_x.attacks import run_attacks
from company_x.corpora import CORPUS_IDS, make_corpora, prepare_corpora
from company_x.generator import generate_source, generate_tables, load_config
from company_x.graph import build_graph, verify_graph
from company_x.projection import project_tables
from company_x.scoring import evaluate_predictions, predict_corpus
from company_x.validation import validate_source
from fb15k_demo.baselines import STRUCTURAL, METHODS


ROOT = Path(__file__).resolve().parents[1]
WORKFLOW_CONFIG = ROOT / "company_x" / "schema_workflow_v2.json"
BASE_TABLES = (
    "branches", "departments", "employees", "customers", "customer_contacts",
    "contracts", "projects", "project_memberships", "employee_compensation",
    "employee_health", "employee_discipline",
)
ROLE_KINDS = {
    "ticket": {"opens_ticket", "assigned_ticket", "reviews_ticket"},
    "email": {"sends_email", "receives_email"},
    "meeting_minutes": {"chairs_meeting", "attends_meeting"},
}


def _group_roles(tables):
    result = defaultdict(lambda: defaultdict(set))
    for row in tables["activity_roles"]:
        result[row["activity_id"]][row["role"]].add(row["employee_id"])
    return result


class CompanyWorkflowSource(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = load_config(WORKFLOW_CONFIG)
        cls.tables = generate_tables(cls.config)

    def test_profile_preserves_the_original_eleven_tables(self):
        old = generate_tables(load_config())
        self.assertEqual(set(self.tables), set(BASE_TABLES) | {"activities", "activity_roles"})
        self.assertEqual(self.config["counts"]["employees"], 200)
        for table in BASE_TABLES:
            with self.subTest(table=table):
                self.assertEqual(self.tables[table], old[table])

    def test_fixed_seed_is_reproducible_and_new_seed_changes_activities(self):
        self.assertEqual(generate_tables(self.config), self.tables)
        changed_config = copy.deepcopy(self.config)
        changed_config["seed"] += 1
        changed = generate_tables(changed_config)
        self.assertEqual(changed, generate_tables(changed_config))
        self.assertNotEqual(changed["activities"], self.tables["activities"])
        self.assertNotEqual(changed["activity_roles"], self.tables["activity_roles"])
        old_config = load_config()
        old_config["seed"] = changed_config["seed"]
        old = generate_tables(old_config)
        for table in BASE_TABLES:
            self.assertEqual(changed[table], old[table])

    def test_workflow_role_and_membership_rules(self):
        self.assertEqual(Counter(row["activity_type"] for row in self.tables["activities"]),
                         {"ticket": 180, "email": 90, "meeting_minutes": 30})
        members = defaultdict(set)
        for row in self.tables["project_memberships"]:
            members[row["project_id"]].add(row["employee_id"])
        roles = _group_roles(self.tables)
        for activity in self.tables["activities"]:
            kind = activity["activity_type"]
            by_role = roles[activity["activity_id"]]
            project_members = members[activity["project_id"]]
            with self.subTest(kind=kind, activity=activity["activity_id"]):
                self.assertEqual(set(by_role), ROLE_KINDS[kind])
                self.assertTrue(set().union(*by_role.values()) <= project_members)
                if kind == "ticket":
                    self.assertTrue(all(len(people) == 1 for people in by_role.values()))
                    self.assertTrue(by_role["assigned_ticket"].isdisjoint(by_role["reviews_ticket"]))
                elif kind == "email":
                    self.assertEqual(len(by_role["sends_email"]), 1)
                    self.assertGreaterEqual(len(by_role["receives_email"]), 1)
                    self.assertLessEqual(len(by_role["receives_email"]), min(4, len(project_members) - 1))
                    self.assertTrue(by_role["sends_email"].isdisjoint(by_role["receives_email"]))
                else:
                    self.assertEqual(len(by_role["chairs_meeting"]), 1)
                    self.assertTrue(by_role["chairs_meeting"] <= by_role["attends_meeting"])
                    self.assertGreaterEqual(len(by_role["attends_meeting"]), 2)
                    self.assertLessEqual(len(by_role["attends_meeting"]), min(6, len(project_members)))

    def test_reviewer_cannot_review_their_own_assignment(self):
        changed = copy.deepcopy(self.tables)
        ticket = next(row for row in changed["activities"] if row["activity_type"] == "ticket")
        rows = [row for row in changed["activity_roles"] if row["activity_id"] == ticket["activity_id"]]
        assignee = next(row["employee_id"] for row in rows if row["role"] == "assigned_ticket")
        next(row for row in rows if row["role"] == "reviews_ticket")["employee_id"] = assignee
        with self.assertRaises(ValueError):
            validate_source(changed, self.config)

    def test_activity_participant_must_belong_to_its_project(self):
        changed = copy.deepcopy(self.tables)
        activity = changed["activities"][0]
        members = {row["employee_id"] for row in changed["project_memberships"]
                   if row["project_id"] == activity["project_id"]}
        outsider = next(row["employee_id"] for row in changed["employees"]
                        if row["employee_id"] not in members)
        next(row for row in changed["activity_roles"]
             if row["activity_id"] == activity["activity_id"])["employee_id"] = outsider
        with self.assertRaises(ValueError):
            validate_source(changed, self.config)

    def test_role_cannot_be_used_for_another_activity_kind(self):
        changed = copy.deepcopy(self.tables)
        ticket = next(row for row in changed["activities"] if row["activity_type"] == "ticket")
        next(row for row in changed["activity_roles"]
             if row["activity_id"] == ticket["activity_id"])["role"] = "sends_email"
        with self.assertRaises(ValueError):
            validate_source(changed, self.config)

    def test_meeting_chair_must_also_attend(self):
        changed = copy.deepcopy(self.tables)
        roles = _group_roles(changed)
        # Leave at least two attendees, so the failure isolates chair inclusion
        # rather than merely violating the minimum meeting size.
        meeting = next(row for row in changed["activities"]
                       if row["activity_type"] == "meeting_minutes"
                       and len(roles[row["activity_id"]]["attends_meeting"]) >= 3)
        chair = next(row["employee_id"] for row in changed["activity_roles"]
                     if row["activity_id"] == meeting["activity_id"] and row["role"] == "chairs_meeting")
        changed["activity_roles"] = [row for row in changed["activity_roles"]
                                     if not (row["activity_id"] == meeting["activity_id"]
                                             and row["role"] == "attends_meeting" and row["employee_id"] == chair)]
        with self.assertRaises(ValueError):
            validate_source(changed, self.config)


class CompanyWorkflowProjection(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = load_config(WORKFLOW_CONFIG)
        cls.tables = generate_tables(cls.config)
        cls.base = project_tables(cls.tables, cls.config)

    def test_role_triples_are_exactly_the_source_facts(self):
        aliases = {(row["entity_type"], row["source_id"]): row["identified_key"]
                   for row in self.base["private_aliases"]}
        predicates = set().union(*ROLE_KINDS.values())
        expected_roles = {(aliases["employee", row["employee_id"]], row["role"],
                           aliases["activity", row["activity_id"]]) for row in self.tables["activity_roles"]}
        self.assertEqual({tuple(row) for row in self.base["triples"] if row[1] in predicates}, expected_roles)
        expected_projects = {(aliases["activity", row["activity_id"]], "activity_in_project",
                              aliases["project", row["project_id"]]) for row in self.tables["activities"]}
        self.assertEqual({tuple(row) for row in self.base["triples"] if row[1] == "activity_in_project"}, expected_projects)
        activity_nodes = [row for row in self.base["entities"] if row["type"] == "activity"]
        self.assertEqual(len(activity_nodes), 300)
        self.assertTrue(all(row["id"].startswith("ACT_") and row["key_role"] == "identified"
                            and row["label"] == row["id"] for row in activity_nodes))

    def test_move_retains_sensitive_facts_and_uses_exact_per_type_quotas(self):
        result = make_corpora(self.base, self.base["answer_keys"], self.config)
        original = set(map(tuple, self.base["triples"]))
        sensitive = {row["predicate"] for row in self.config["sensitive_relations"]}
        original_sensitive = {row for row in original if row[1] in sensitive}
        employee_roles = set().union(*ROLE_KINDS.values())
        self.assertTrue(employee_roles <= set(self.config["move_policy"]["eligible_predicates"]["employee"]))
        for spec in self.config["corpora"]:
            rate = spec["id"]
            graph = set(map(tuple, result[rate]["triples"]))
            self.assertEqual({row for row in graph if row[1] in sensitive}, original_sensitive)
            self.assertEqual(len(graph), len(original))
            before = {tuple(row["before_triple"]) for row in result[rate]["events"]}
            after = {tuple(row["after_triple"]) for row in result[rate]["events"]}
            self.assertEqual(graph, (original - before) | after)
            self.assertFalse(graph & before)
            if spec["kind"] != "systematic":
                for stats in result[rate]["summary"]["by_subject_type"].values():
                    expected = int((Decimal(str(spec["rate"])) * stats["eligible_triples"])
                                   .quantize(Decimal("1"), rounding=ROUND_HALF_UP))
                    self.assertEqual(stats["moved_triples"], expected)
        self.assertTrue({tuple(row["before_triple"]) for row in result["10"]["events"]}
                        <= {tuple(row["before_triple"]) for row in result["15_nested"]["events"]})

    def test_predictions_accept_only_public_graph_and_ignore_evaluation_truth(self):
        public = {key: self.base[key] for key in ("triples", "entities", "subjects", "candidates")}
        predictions, scores = predict_corpus(public, self.config["seed"], "00")
        before = copy.deepcopy(predictions)
        answers = copy.deepcopy(self.base["answer_keys"])
        employees = [row for row in answers if row["subject_type"] == "employee"]
        employees[0]["identified_key"], employees[1]["identified_key"] = (
            employees[1]["identified_key"], employees[0]["identified_key"])
        evaluate_predictions(predictions, scores, public["candidates"], answers)
        self.assertEqual(predictions, before)
        for row in predictions:
            self.assertEqual(set(row), {"corpus", "target", "subject_type", "methods"})
            self.assertEqual(set(row["methods"]), set(METHODS))
            self.assertNotIn("truth", row)
            self.assertTrue(all("evaluation" not in method for method in row["methods"].values()))
            self.assertTrue(all(row["methods"][method]["prediction"] is None for method in STRUCTURAL))


class CompanyWorkflowFiles(unittest.TestCase):
    def test_v2_roundtrip_full_pipeline_privacy_and_zero_move_abstention(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            old_source, source, demo = root / "v1", root / "v2", root / "demo"
            generate_source(output_root=old_source)
            generate_source(config_path=WORKFLOW_CONFIG, output_root=source)
            for table in BASE_TABLES:
                relative = f"source/{table}.jsonl"
                self.assertEqual((old_source / relative).read_bytes(), (source / relative).read_bytes())
            build_graph(source, demo)
            base_bytes = {path.relative_to(demo): path.read_bytes() for path in demo.rglob("*") if path.is_file()}
            prepare_corpora(source, demo)
            manifest = run_attacks(source, demo)
            self.assertEqual(manifest["methods_complete"], 9)
            checked = verify_graph(source, demo)
            self.assertEqual(checked["status"], "passed")
            self.assertEqual(checked["extensions"]["attacks"]["methods_complete"], 9)
            for name, raw in base_bytes.items():
                self.assertEqual((demo / name).read_bytes(), raw)
            zero = json.loads((demo / "corpora/00/attacks_summary.json").read_text(encoding="utf-8"))
            for subject in zero["by_subject_type"].values():
                for method in STRUCTURAL:
                    self.assertEqual(subject["methods"][method]["hits"], 0)
                    self.assertEqual(subject["methods"][method]["answered"], 0)
            tables = generate_tables(load_config(WORKFLOW_CONFIG))
            private_ids = {row[field] for rows in tables.values() for row in rows for field in row
                           if field.endswith("_id") and isinstance(row[field], str)}
            public_nodes = [json.loads(line) for line in
                            (demo / "corpora/00/entities.jsonl").read_text(encoding="utf-8").splitlines()]
            self.assertTrue(private_ids.isdisjoint({row["id"] for row in public_nodes}))
            self.assertFalse((demo / "evaluation").exists())
            self.assertFalse((demo / "vault").exists())
            self.assertFalse((demo / "source").exists())
            for rate in CORPUS_IDS:
                rows = [json.loads(line) for line in
                        (demo / f"corpora/{rate}/attacks.jsonl").read_text(encoding="utf-8").splitlines()]
                self.assertEqual(len(rows), 300)
                self.assertTrue(all(set(row) == {"corpus", "target", "subject_type", "methods"} for row in rows))
                self.assertFalse(any("evaluation" in method for row in rows for method in row["methods"].values()))


if __name__ == "__main__":
    unittest.main()

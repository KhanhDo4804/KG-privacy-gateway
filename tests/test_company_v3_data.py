import json
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from company_rag.v3_dataset import fingerprint, generate, json_bytes, load_dataset
from company_rag.v3_validation import validate_dataset


class MinhHoaV3Data(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.root = Path(temp.name)
        cls.seed_4242 = cls.root / "4242"
        cls.seed_7 = cls.root / "7"
        generate(4242, cls.seed_4242)
        generate(7, cls.seed_7)

    def test_both_seeds_pass_v1_to_v6_with_reproduction(self):
        for seed, folder in ((4242, self.seed_4242), (7, self.seed_7)):
            with self.subTest(seed=seed):
                result = validate_dataset(folder, reproduce=True)
                self.assertEqual(result["checks"], dict.fromkeys(("V1", "V2", "V3", "V4", "V5", "V6"), "passed"))
                profile = result["data_profile"]
                self.assertEqual(profile["employees"], 600)
                self.assertEqual(profile["outsiders_in_source"], 1200)
                self.assertEqual(sum(profile["employees_by_source_equivalence_set_size"].values()), 600)
                self.assertEqual(sum(profile["project_size_histogram"].values()), 60)

    def test_source_keeps_fictional_contacts_consistent_geography_and_assignments(self):
        for seed, folder in ((4242, self.seed_4242), (7, self.seed_7)):
            with self.subTest(seed=seed):
                _, artifacts = load_dataset(folder)
                provinces = artifacts["geography.json"]["provinces"]
                source = artifacts["source.json"]
                employees, projects = source["employees"], source["projects"]
                self.assertEqual(len(provinces), 34)
                self.assertTrue(all(5 <= len(province["communes"]) <= 15 for province in provinces))
                commune_parents = {commune["id"]: province["id"] for province in provinces
                                   for commune in province["communes"]}
                self.assertEqual(Counter(row["branch"] for row in employees),
                                 {"BRANCH_01": 360, "BRANCH_48": 60, "BRANCH_79": 180})
                self.assertEqual(len({row["department"] for row in employees}), 12)

                managers = {row["id"]: row["manager"] for row in employees}
                self.assertEqual(sum(manager is None for manager in managers.values()), 1)
                memberships = defaultdict(list)
                self.assertEqual(len(projects), 60)
                for project in projects:
                    members = set(project["members"])
                    self.assertEqual(len(project["members"]), len(members))
                    self.assertTrue(2 <= len(members) <= 25 and project["leader"] in members)
                    self.assertTrue(members <= managers.keys())
                    for employee_id in members:
                        memberships[employee_id].append(project["id"])
                project_statuses = {project["id"]: project["status"] for project in projects}

                payroll = defaultdict(list)
                for row in source["payroll"]:
                    payroll[row["employee_id"]].append(row["amount_vnd"])
                self.assertEqual(payroll.keys(), managers.keys())
                bands = artifacts["plan.json"]["source"]["hr"]["salary_bands"]
                for row in employees:
                    self.assertTrue(row["email"].endswith("@example.test"))
                    self.assertEqual(commune_parents[row["born_in"]], row["birth_province"])
                    self.assertTrue(row["medical_condition"] is not None or row["treatment"] is None)
                    self.assertCountEqual(row["projects"], memberships[row["id"]])
                    statuses = Counter(project_statuses[project] for project in row["projects"])
                    self.assertIn(statuses["active"], (1, 2))
                    self.assertLessEqual(statuses["completed"], 3)

                    amounts = payroll[row["id"]]
                    self.assertEqual(len(amounts), 3)
                    average = sum(amounts) / len(amounts)
                    expected_band = max((band for band in bands if band["min_vnd"] <= average),
                                        key=lambda band: band["min_vnd"])
                    self.assertEqual(row["salary_band"], expected_band["id"])

                    path = set()
                    ancestor = row["id"]
                    while ancestor is not None:
                        self.assertNotIn(ancestor, path)
                        path.add(ancestor)
                        ancestor = managers[ancestor]

    def test_manifest_rejects_modified_bytes(self):
        destination = self.root / "changed-bytes"
        generate(7, destination)
        release = destination / "release/L0.json"
        release.write_bytes(release.read_bytes() + b" ")
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            load_dataset(destination)

    def test_rehashed_sensitive_node_in_public_web_is_still_rejected(self):
        destination = self.root / "changed-public"
        manifest = generate(7, destination)
        relative = "public_web/high.json"
        release = destination / relative
        graph = json.loads(release.read_bytes())
        graph["nodes"].append({"id": "TEST_SENSITIVE", "label": "Dữ liệu riêng", "type": "salary_band", "key_role": "value"})
        content = json_bytes(graph)
        release.write_bytes(content)
        manifest["files"][relative] = fingerprint(content)
        (destination / "manifest.json").write_bytes(json_bytes(manifest))
        with self.assertRaisesRegex(ValueError, "V4"):
            validate_dataset(destination)

    def test_rehashed_missing_label_error_is_still_rejected(self):
        destination = self.root / "changed-label-errors"
        manifest = generate(4242, destination)
        relative = "evaluation/label_errors.json"
        path = destination / relative
        content = json_bytes(json.loads(path.read_bytes())[1:])
        path.write_bytes(content)
        manifest["files"][relative] = fingerprint(content)
        (destination / "manifest.json").write_bytes(json_bytes(manifest))
        with self.assertRaisesRegex(ValueError, "V3"):
            validate_dataset(destination)

    def test_full_mask_keeps_subjects_and_public_name_aliases(self):
        _, data = load_dataset(self.seed_4242)
        nodes = data["release/L3.json"]["nodes"]
        self.assertEqual(sum(node["key_role"] == "masked" for node in nodes), 600)
        self.assertFalse(any(node["id"].startswith(("EMP_", "PUB_")) for node in nodes))
        self.assertTrue(all(node["label"] == node["id"] for node in nodes))
        previous = set()
        for level in ("L0", "L1", "L2", "L3"):
            triples = set(map(tuple, data[f"release/{level}.json"]["triples"]))
            self.assertLess(previous, triples)
            self.assertTrue(all(head.startswith("ANO_") and tail.startswith("ANO_")
                                for head, relation, tail in triples if relation == "reports_to"))
            previous = triples
        profiles = {node["id"] for node in data["public_web/high.json"]["nodes"] if node["type"] == "public_person"}
        alias_keys = {row["entity_id"] for row in data["public_web/entity_aliases.json"] if row["alias_type"] == "profile_name"}
        self.assertEqual(profiles, alias_keys)

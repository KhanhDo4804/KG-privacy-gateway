from __future__ import annotations

from collections import Counter
import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from company_x.generator import generate_source, generate_tables, load_config
from company_x.graph import build_graph, validate_graph, verify_graph
from company_x.projection import project_tables


def public_part(graph):
    return {key: graph[key] for key in ("triples", "entities", "subjects", "candidates")}


def file_bytes(root):
    return {path.relative_to(root): path.read_bytes()
            for path in root.rglob("*") if path.is_file()}


class CompanyGraphProjection(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = load_config()
        cls.tables = generate_tables(cls.config)
        cls.graph = project_tables(cls.tables, cls.config)

    def test_each_source_fact_is_projected_with_the_correct_key(self):
        graph, tables = self.graph, self.tables
        aliases = {(row["entity_type"], row["source_id"]): row["identified_key"]
                   for row in graph["private_aliases"]}
        masked = {row["identified_key"]: row["masked_key"] for row in graph["answer_keys"]}
        values = {(row["type"], row["label"]): row["id"]
                  for row in graph["entities"] if row["key_role"] == "value"}
        departments = {row["department_id"]: row for row in tables["departments"]}
        expected = set()

        def source(kind, key):
            return aliases[kind, key]

        for row in tables["employees"]:
            employee = source("employee", row["employee_id"])
            expected.add((employee, "member_of_department", source("department", row["department_id"])))
            expected.add((employee, "works_at_branch", source("branch", departments[row["department_id"]]["branch_id"])))
            expected.add((employee, "has_job_title", values["job_title", row["job_title"]]))
            if row["manager_id"] is not None:
                expected.add((employee, "reports_to", source("employee", row["manager_id"])))
        for row in tables["project_memberships"]:
            expected.add((source("employee", row["employee_id"]), "works_on_project", source("project", row["project_id"])))
        for row in tables["departments"]:
            expected.add((source("department", row["department_id"]), "department_at_branch", source("branch", row["branch_id"])))
        for row in tables["projects"]:
            project = source("project", row["project_id"])
            expected.add((source("employee", row["lead_employee_id"]), "leads_project", project))
            expected.add((project, "project_in_department", source("department", row["department_id"])))
            expected.add((project, "project_under_contract", source("contract", row["contract_id"])))
        for row in tables["contracts"]:
            contract = source("contract", row["contract_id"])
            expected.add((contract, "contract_for_customer", source("customer", row["customer_id"])))
            expected.add((contract, "managed_by_employee", source("employee", row["account_manager_id"])))
            expected.add((contract, "has_contract_type", values["contract_type", row["contract_type"]]))
            expected.add((masked[contract], "contract_value", values["money", f"Money:VND:{row['value_vnd']}"]))
        for row in tables["customer_contacts"]:
            expected.add((source("contact", row["contact_id"]), "contact_for_customer", source("customer", row["customer_id"])))
        for row in tables["customers"]:
            expected.add((source("customer", row["customer_id"]), "customer_in_industry", values["industry", row["industry"]]))
        for table, field, relation, value_type, label_prefix in (
            ("employee_compensation", "monthly_salary_vnd", "monthly_salary", "money", "Money:VND:"),
            ("employee_health", "condition_category", "health_condition", "health_category", "HealthCategory:"),
            ("employee_discipline", "action_category", "disciplinary_action", "discipline_category", "DisciplineCategory:"),
        ):
            for row in tables[table]:
                head = masked[source("employee", row["employee_id"])]
                expected.add((head, relation, values[value_type, label_prefix + str(row[field])]))
        self.assertEqual(set(map(tuple, graph["triples"])), expected)
        self.assertEqual(len(graph["triples"]), len(expected))
        self.assertEqual(len(expected), 2098)
        self.assertEqual(len({triple[1] for triple in expected}), 18)
        self.assertEqual(validate_graph(graph, tables, self.config)["status"], "passed")

    def test_candidate_and_subject_registries_cover_exact_protected_populations(self):
        graph = self.graph
        entities = {row["id"]: row for row in graph["entities"]}
        self.assertEqual(len(entities), len(graph["entities"]))
        self.assertEqual(Counter(row["subject_type"] for row in graph["subjects"]),
                         {"employee": 200, "contract": 100})
        self.assertEqual(len(graph["answer_keys"]), 300)
        self.assertEqual(set(graph["candidates"]), {"employee", "contract"})
        for kind, expected in (("employee", 200), ("contract", 100)):
            candidates = graph["candidates"][kind]
            self.assertEqual(len(candidates), expected)
            self.assertEqual(len(set(candidates)), expected)
            self.assertEqual(set(candidates), {
                row["identified_key"] for row in graph["private_aliases"] if row["entity_type"] == kind
            })
            for node in candidates:
                self.assertEqual(entities[node]["type"], kind)
                self.assertEqual(entities[node]["key_role"], "identified")
        for row in graph["subjects"]:
            self.assertEqual(set(row), {"masked_key", "subject_type"})
            self.assertEqual(entities[row["masked_key"]]["key_role"], "masked")
        for head, _, tail in graph["triples"]:
            self.assertIn(head, entities)
            self.assertIn(tail, entities)

    def test_two_key_names_and_export_positions_do_not_form_direct_pairings(self):
        graph = self.graph
        pairs = {row["identified_key"]: row["masked_key"] for row in graph["answer_keys"]}
        for identified, masked in pairs.items():
            self.assertRegex(identified, r"^(EMP|CON)_I_[0-9A-Fa-f]{16}$")
            self.assertRegex(masked, r"^(EMP|CON)_M_[0-9A-Fa-f]{16}$")
            self.assertNotEqual(identified[-16:], masked[-16:])
        for kind in ("employee", "contract"):
            identified_order = [row["id"] for row in graph["entities"]
                                if row["type"] == kind and row["key_role"] == "identified"]
            masked_order = [row["masked_key"] for row in graph["subjects"] if row["subject_type"] == kind]
            self.assertNotEqual([pairs[node] for node in identified_order], masked_order)

    def test_public_graph_excludes_source_identifiers_and_direct_person_fields(self):
        text = json.dumps(public_part(self.graph), ensure_ascii=False)
        for table, rows in self.tables.items():
            for row in rows:
                for field, value in row.items():
                    if field.endswith("_id") and value is not None:
                        self.assertNotIn(value, text)
                    if field in ("full_name", "email", "phone", "address", "organization_name"):
                        self.assertNotIn(value, text)
        for entity in self.graph["entities"]:
            self.assertEqual(set(entity), {"id", "type", "key_role", "label"})
            if entity["type"] in ("employee", "contract", "contact", "customer"):
                self.assertEqual(entity["label"], entity["id"])

    def test_same_named_people_remain_distinct_nodes(self):
        changed = copy.deepcopy(self.tables)
        first, second = changed["employees"][:2]
        second["full_name"] = first["full_name"]
        graph = project_tables(changed, self.config)
        employee_aliases = {row["source_id"]: row["identified_key"] for row in graph["private_aliases"]
                            if row["entity_type"] == "employee"}
        self.assertNotEqual(employee_aliases[first["employee_id"]], employee_aliases[second["employee_id"]])
        self.assertEqual(len(set(employee_aliases.values())), 200)

    def test_person_information_embedded_in_anchor_labels_is_withheld(self):
        changed = copy.deepcopy(self.tables)
        employee = changed["employees"][0]
        changed["projects"][0]["name"] = "Dự án của " + employee["full_name"]
        changed["departments"][0]["name"] = "Liên hệ " + employee["email"]
        changed["branches"][0]["name"] = "Chi nhánh " + employee["employee_id"]
        graph = project_tables(changed, self.config)
        text = json.dumps(public_part(graph), ensure_ascii=False)
        for value in (employee["full_name"], employee["email"], employee["employee_id"]):
            self.assertNotIn(value, text)

    def test_same_typed_money_value_is_shared_across_salary_and_contract(self):
        changed = copy.deepcopy(self.tables)
        changed["employee_compensation"][0]["monthly_salary_vnd"] = 50000000
        changed["contracts"][0]["value_vnd"] = 50000000
        graph = project_tables(changed, self.config)
        money = [row["id"] for row in graph["entities"]
                 if row["type"] == "money" and row["label"] == "Money:VND:50000000"]
        self.assertEqual(len(money), 1)
        self.assertTrue(any(relation == "monthly_salary" and tail == money[0]
                            for _, relation, tail in graph["triples"]))
        self.assertTrue(any(relation == "contract_value" and tail == money[0]
                            for _, relation, tail in graph["triples"]))

    def test_source_row_order_does_not_change_graph_or_private_mapping(self):
        reordered = {name: list(reversed(rows)) for name, rows in self.tables.items()}
        self.assertEqual(project_tables(reordered, self.config), self.graph)

    def test_projection_is_independent_of_python_hash_seed(self):
        code = (
            "import hashlib, json; "
            "from company_x.generator import load_config, generate_tables; "
            "from company_x.projection import project_tables; "
            "config = load_config(); "
            "graph = project_tables(generate_tables(config), config); "
            "raw = json.dumps(graph, ensure_ascii=False, sort_keys=True).encode('utf-8'); "
            "print(hashlib.sha256(raw).hexdigest())"
        )
        digests = []
        for seed in ("1", "2"):
            completed = subprocess.run(
                [sys.executable, "-c", code],
                cwd=Path(__file__).resolve().parents[1],
                env={**os.environ, "PYTHONHASHSEED": seed},
                check=True, capture_output=True, text=True, timeout=60,
            )
            digests.append(completed.stdout.strip())
        self.assertRegex(digests[0], r"^[0-9a-f]{64}$")
        self.assertEqual(digests[0], digests[1])

    def test_different_seed_changes_keys(self):
        config = copy.deepcopy(self.config)
        config["seed"] += 1
        changed = project_tables(generate_tables(config), config)
        self.assertNotEqual(changed["candidates"], self.graph["candidates"])
        self.assertEqual(validate_graph(changed, generate_tables(config), config)["status"], "passed")

    def test_changed_relation_policy_is_not_silently_ignored(self):
        config = copy.deepcopy(self.config)
        config["sensitive_relations"][0]["endpoint"] = "tail"
        with self.assertRaises(ValueError):
            project_tables(self.tables, config)


class CompanyGraphValidation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = load_config()
        cls.tables = generate_tables(cls.config)
        cls.graph = project_tables(cls.tables, cls.config)

    def test_sensitive_fact_on_identified_head_is_rejected(self):
        graph = copy.deepcopy(self.graph)
        answers = {row["masked_key"]: row["identified_key"] for row in graph["answer_keys"]}
        index = next(i for i, (_, relation, _) in enumerate(graph["triples"]) if relation == "monthly_salary")
        head, relation, tail = graph["triples"][index]
        graph["triples"][index] = (answers[head], relation, tail)
        with self.assertRaises(ValueError):
            validate_graph(graph, self.tables, self.config)

    def test_missing_registry_node_is_rejected(self):
        graph = copy.deepcopy(self.graph)
        graph["entities"].pop()
        with self.assertRaises(ValueError):
            validate_graph(graph, self.tables, self.config)

    def test_extra_identity_link_is_rejected(self):
        graph = copy.deepcopy(self.graph)
        answer = graph["answer_keys"][0]
        graph["triples"].append((answer["masked_key"], "same_as", answer["identified_key"]))
        with self.assertRaises(ValueError):
            validate_graph(graph, self.tables, self.config)

    def test_swapped_answer_keys_are_rejected(self):
        graph = copy.deepcopy(self.graph)
        first, second = [row for row in graph["answer_keys"] if row["subject_type"] == "employee"][:2]
        first["identified_key"], second["identified_key"] = second["identified_key"], first["identified_key"]
        with self.assertRaises(ValueError):
            validate_graph(graph, self.tables, self.config)

    def test_person_name_in_entity_label_is_rejected(self):
        graph = copy.deepcopy(self.graph)
        graph["entities"][0]["label"] = self.tables["employees"][0]["full_name"]
        with self.assertRaises(ValueError):
            validate_graph(graph, self.tables, self.config)

    def test_escaped_person_name_in_permitted_anchor_label_is_rejected(self):
        tables = copy.deepcopy(self.tables)
        name = 'Nguyễn "Minh" An\\Bình'
        tables["employees"][0]["full_name"] = name
        branch = tables["branches"][0]
        branch["name"] = "Chi nhánh của " + name
        graph = project_tables(tables, self.config)
        alias = next(row["identified_key"] for row in graph["private_aliases"]
                     if row["entity_type"] == "branch" and row["source_id"] == branch["branch_id"])
        entity = next(row for row in graph["entities"] if row["id"] == alias)
        self.assertEqual(entity["label"], alias)
        self.assertEqual(validate_graph(graph, tables, self.config)["status"], "passed")
        # This is an allowed source anchor label, so checking the field allowlist
        # alone cannot reject it. Raw JSON also escapes the sensitive name.
        entity["label"] = branch["name"]
        self.assertNotIn(name, json.dumps(public_part(graph), ensure_ascii=False))
        with self.assertRaisesRegex(ValueError, "Privacy check failed"):
            validate_graph(graph, tables, self.config)


class CompanyGraphFiles(unittest.TestCase):
    def test_same_source_can_be_exported_to_another_empty_demo_directory(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            source, first, second = base / "source", base / "demo_one", base / "demo_two"
            generate_source(output_root=source)
            one = build_graph(source_root=source, demo_root=first)
            private_before = file_bytes(source)
            two = build_graph(source_root=source, demo_root=second)
            self.assertEqual(one, two)
            self.assertEqual(file_bytes(first), file_bytes(second))
            self.assertEqual(file_bytes(source), private_before)
            self.assertEqual(verify_graph(source_root=source, demo_root=second)["status"], "passed")

    def test_exports_are_reproducible_and_private_keys_stay_private(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            exports = []
            for suffix in ("one", "two"):
                source, demo = base / f"source_{suffix}", base / f"demo_{suffix}"
                generate_source(output_root=source)
                original_source = file_bytes(source)
                manifest = build_graph(source_root=source, demo_root=demo)
                self.assertEqual(verify_graph(source_root=source, demo_root=demo)["status"], "passed")
                for relative, contents in original_source.items():
                    self.assertEqual((source / relative).read_bytes(), contents)
                self.assertTrue((source / "vault/release_aliases.jsonl").is_file())
                self.assertTrue((source / "evaluation/answer_keys.jsonl").is_file())
                self.assertTrue((source / "graph_manifest.json").is_file())
                exported = file_bytes(demo)
                expected_files = {
                    Path("manifest.json"), Path("privacy_report.json"),
                    *(Path("corpora/00") / name for name in (
                        "triples.tsv", "entities.jsonl", "subjects.json", "candidates.json", "summary.json")),
                }
                self.assertEqual(set(exported), expected_files)
                self.assertEqual(build_graph(source_root=source, demo_root=demo), manifest)
                self.assertEqual(file_bytes(demo), exported)
                exports.append(exported)
            self.assertEqual(exports[0], exports[1])

    def test_modified_public_graph_is_rejected_without_overwriting_it(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            source, demo = base / "source", base / "demo"
            generate_source(output_root=source)
            build_graph(source_root=source, demo_root=demo)
            path = demo / "corpora/00/triples.tsv"
            path.write_bytes(path.read_bytes() + b"extra\tsame_as\textra\n")
            edited = path.read_bytes()
            with self.assertRaises(ValueError):
                verify_graph(source_root=source, demo_root=demo)
            with self.assertRaises(ValueError):
                build_graph(source_root=source, demo_root=demo)
            self.assertEqual(path.read_bytes(), edited)

    def test_modified_private_answer_key_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            source, demo = base / "source", base / "demo"
            generate_source(output_root=source)
            build_graph(source_root=source, demo_root=demo)
            path = source / "evaluation/answer_keys.jsonl"
            path.write_bytes(path.read_bytes() + b"{}\n")
            with self.assertRaises(ValueError):
                verify_graph(source_root=source, demo_root=demo)

    def test_unexpected_public_identity_mapping_is_rejected_even_with_matching_checksum(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            source, demo = base / "source", base / "demo"
            generate_source(output_root=source)
            build_graph(source_root=source, demo_root=demo)
            answer = json.loads((source / "evaluation/answer_keys.jsonl").read_text(encoding="utf-8").splitlines()[0])
            manifest_path = demo / "manifest.json"
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest["identity_map"] = {answer["masked_key"]: answer["identified_key"]}
            modified = (json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8")
            manifest_path.write_bytes(modified)
            private_path = source / "graph_manifest.json"
            private = json.loads(private_path.read_text(encoding="utf-8"))
            private["demo_manifest_sha256"] = hashlib.sha256(modified).hexdigest()
            private_path.write_text(json.dumps(private, ensure_ascii=False, sort_keys=True), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Unexpected public manifest metadata"):
                verify_graph(source_root=source, demo_root=demo)

    def test_overlapping_private_and_public_roots_are_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "source"
            generate_source(output_root=source)
            for demo in (source, source.parent, source / "demo"):
                with self.subTest(demo=demo):
                    with self.assertRaises(ValueError):
                        build_graph(source_root=source, demo_root=demo)

    def test_invalid_source_is_rejected_before_public_output_is_created(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            source, demo = base / "source", base / "demo"
            generate_source(output_root=source)
            (source / "source/employees.jsonl").write_text("{}\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                build_graph(source_root=source, demo_root=demo)
            self.assertFalse(demo.exists())


if __name__ == "__main__":
    unittest.main()

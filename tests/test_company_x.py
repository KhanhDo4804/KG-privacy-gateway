from __future__ import annotations

import copy
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from company_x.generator import (
    generate_source,
    generate_tables,
    load_config,
    verify_source,
)
from company_x.validation import validate_source


class CompanySourceGeneration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = load_config()
        cls.tables = generate_tables(cls.config)

    def test_source_matches_frozen_population_and_relations(self):
        report = validate_source(self.tables, self.config)
        self.assertEqual(report["status"], "passed")
        expected_counts = {
            "branches": 3,
            "departments": 10,
            "employees": 200,
            "customers": 100,
            "customer_contacts": 100,
            "contracts": 100,
            "projects": 30,
            "employee_compensation": 200,
            "employee_health": 40,
            "employee_discipline": 20,
        }
        self.assertEqual(set(self.tables), {*expected_counts, "project_memberships"})
        for table, count in expected_counts.items():
            with self.subTest(table=table):
                self.assertEqual(len(self.tables[table]), count)

    def test_same_seed_reproduces_all_source_records(self):
        self.assertEqual(self.tables, generate_tables(copy.deepcopy(self.config)))

    def test_different_seed_changes_data_but_preserves_constraints(self):
        config = copy.deepcopy(self.config)
        config["seed"] += 1
        changed = generate_tables(config)
        self.assertNotEqual(self.tables["employees"], changed["employees"])
        self.assertEqual(validate_source(changed, config)["status"], "passed")

    def test_infeasible_project_capacity_is_rejected(self):
        config = copy.deepcopy(self.config)
        # Thirty projects with at most twenty people cannot hold 200 * 30
        # required memberships, regardless of the assignment algorithm.
        config["constraints"]["projects_per_employee"] = {"min": 30, "max": 30}
        with self.assertRaises(ValueError):
            generate_tables(config)

    def test_extreme_snapshot_dates_fail_before_creating_output(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for snapshot in ("0001-01-01", "9999-12-31"):
                with self.subTest(snapshot=snapshot):
                    config = copy.deepcopy(self.config)
                    config["snapshot_date"] = snapshot
                    with self.assertRaises(ValueError):
                        generate_tables(config)
                    config_path = root / f"{snapshot}.json"
                    config_path.write_text(json.dumps(config), encoding="utf-8")
                    output = root / snapshot
                    with self.assertRaises(ValueError):
                        generate_source(config_path=config_path, output_root=output)
                    self.assertFalse(output.exists())

    def test_duplicate_json_keys_and_nan_are_rejected(self):
        encoded = json.dumps(self.config, ensure_ascii=False)
        invalid_inputs = {
            "duplicate_seed": '{"seed": 4242,' + encoded[1:],
            "nan": encoded[:-1] + ', "unused": NaN}',
        }
        with tempfile.TemporaryDirectory() as folder:
            for name, text in invalid_inputs.items():
                with self.subTest(name=name):
                    path = Path(folder) / f"{name}.json"
                    path.write_text(text, encoding="utf-8")
                    with self.assertRaises(ValueError):
                        load_config(path)


class CompanySourceValidation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = load_config()
        cls.baseline = generate_tables(cls.config)

    def setUp(self):
        self.tables = copy.deepcopy(self.baseline)

    def assertInvalid(self):
        with self.assertRaises(ValueError):
            validate_source(self.tables, self.config)

    def test_dangling_foreign_key_is_rejected(self):
        self.tables["employees"][0]["department_id"] = "00000000-0000-0000-0000-000000000000"
        self.assertInvalid()

    def test_disconnected_manager_cycle_is_rejected(self):
        managers = {row["manager_id"] for row in self.tables["employees"]
                    if row["manager_id"] is not None}
        nonroot_managers = [row for row in self.tables["employees"]
                            if row["employee_id"] in managers and row["manager_id"] is not None]
        first, second = nonroot_managers[:2]
        first["manager_id"] = second["employee_id"]
        second["manager_id"] = first["employee_id"]
        self.assertInvalid()

    def test_project_lead_must_be_a_member(self):
        project = self.tables["projects"][0]
        members = {row["employee_id"] for row in self.tables["project_memberships"]
                   if row["project_id"] == project["project_id"]}
        project["lead_employee_id"] = next(
            row["employee_id"] for row in self.tables["employees"]
            if row["employee_id"] not in members
        )
        self.assertInvalid()

    def test_duplicate_membership_is_rejected(self):
        self.tables["project_memberships"].append(
            copy.deepcopy(self.tables["project_memberships"][0])
        )
        self.assertInvalid()

    def test_employee_cannot_be_left_without_a_project(self):
        employee_id = self.tables["employees"][0]["employee_id"]
        self.tables["project_memberships"] = [
            row for row in self.tables["project_memberships"]
            if row["employee_id"] != employee_id
        ]
        self.assertInvalid()

    def test_money_requires_integer_and_allowed_range_and_step(self):
        for table, field, constraint in (
            ("employee_compensation", "monthly_salary_vnd", "monthly_salary_vnd"),
            ("contracts", "value_vnd", "contract_value_vnd"),
        ):
            limits = self.config["constraints"][constraint]
            for value in (float(limits["min"]), True, limits["min"] - 1,
                          limits["max"] + limits["step"], limits["min"] + 1):
                with self.subTest(table=table, value=value):
                    self.tables = copy.deepcopy(self.baseline)
                    self.tables[table][0][field] = value
                    self.assertInvalid()

    def test_sensitive_category_must_come_from_declared_vocabulary(self):
        self.tables["employee_health"][0]["condition_category"] = "undeclared_category"
        self.assertInvalid()

    def test_contract_dates_cannot_be_reversed(self):
        contract = self.tables["contracts"][0]
        contract["start_date"], contract["end_date"] = "2026-10-02", "2026-10-01"
        self.assertInvalid()

    def test_duplicate_email_is_rejected(self):
        self.tables["employees"][1]["email"] = self.tables["employees"][0]["email"]
        self.assertInvalid()


class CompanySourceFiles(unittest.TestCase):
    def test_exports_are_independent_of_python_hash_seed(self):
        code = (
            "from pathlib import Path; import sys; "
            "from company_x.generator import generate_source; "
            "generate_source(output_root=Path(sys.argv[1]))"
        )
        with tempfile.TemporaryDirectory() as folder:
            exports = []
            for seed in ("1", "2"):
                root = Path(folder) / seed
                subprocess.run(
                    [sys.executable, "-c", code, str(root)],
                    cwd=Path(__file__).resolve().parents[1],
                    env={**os.environ, "PYTHONHASHSEED": seed},
                    check=True, capture_output=True, text=True, timeout=60,
                )
                exports.append({path.relative_to(root): path.read_bytes()
                                for path in root.rglob("*") if path.is_file()})
            self.assertEqual(exports[0], exports[1])

    def test_export_is_byte_reproducible_and_hashes_cover_source_tables(self):
        with tempfile.TemporaryDirectory() as folder:
            first, second = Path(folder) / "first", Path(folder) / "second"
            one = generate_source(output_root=first)
            two = generate_source(output_root=second)
            self.assertEqual(one, two)
            first_files = {path.relative_to(first): path.read_bytes()
                           for path in first.rglob("*") if path.is_file()}
            second_files = {path.relative_to(second): path.read_bytes()
                            for path in second.rglob("*") if path.is_file()}
            self.assertEqual(first_files, second_files)
            self.assertEqual(len(one["files"]), 11)
            for table, info in one["files"].items():
                with self.subTest(table=table):
                    raw = (first / info["path"]).read_bytes()
                    self.assertEqual(hashlib.sha256(raw).hexdigest(), info["sha256"])
                    self.assertEqual(len(raw.splitlines()), info["rows"])
            self.assertEqual(verify_source(first)["status"], "passed")
            self.assertEqual(generate_source(output_root=first), one)
            self.assertEqual((first / "manifest.json").read_bytes(),
                             first_files[Path("manifest.json")])

    def test_tampered_source_is_rejected_and_not_overwritten(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / "dataset"
            manifest = generate_source(output_root=root)
            path = root / manifest["files"]["employees"]["path"]
            rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
            rows[0]["job_title"] = "Manual edit that must be preserved"
            changed = ("\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + "\n")
            path.write_text(changed, encoding="utf-8")
            original_edited_bytes = path.read_bytes()
            with self.assertRaises(ValueError):
                verify_source(root)
            with self.assertRaises(ValueError):
                generate_source(output_root=root)
            self.assertEqual(path.read_bytes(), original_edited_bytes)

    def test_missing_source_table_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / "dataset"
            manifest = generate_source(output_root=root)
            (root / manifest["files"]["contracts"]["path"]).unlink()
            with self.assertRaises((ValueError, FileNotFoundError)):
                verify_source(root)


if __name__ == "__main__":
    unittest.main()

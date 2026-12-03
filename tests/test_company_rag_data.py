"""Independent multi-seed and corruption checks for the company RAG release."""
from __future__ import annotations

from collections import Counter
import csv
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from company_rag.scoring import (directory_snapshot, evaluate_inspection, extract_document_facts,
                                 inspect_dataset)
from company_rag.validation import read_tables, validate_data


ROOT = Path(__file__).resolve().parents[1]
TMP = ROOT / "tmp"


def read_csv(folder, name):
    with (folder / (name + ".csv")).open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def rewrite_csv(folder, name, rows):
    path = folder / (name + ".csv")
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


class GeneratedCompanyData(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        TMP.mkdir(exist_ok=True)
        cls.temporary = tempfile.TemporaryDirectory(dir=TMP, prefix="company-rag-tests-")
        cls.work = Path(cls.temporary.name).resolve()
        if not cls.work.is_relative_to(TMP.resolve()):
            raise RuntimeError("Verification directory escaped the workspace")
        cls.folders = {}
        for seed in (4242, 7):
            copies = []
            for copy in (1, 2):
                folder = cls.work / f"seed-{seed}-copy-{copy}"
                result = subprocess.run(
                    [sys.executable, str(ROOT / "generate_data.py"), "--seed", str(seed), "--profile", "demo", "--out", str(folder)],
                    cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=30,
                )
                if result.returncode:
                    raise AssertionError(f"Generator failed for seed {seed}: {result.stderr}")
                copies.append(folder)
            cls.folders[seed] = copies

    @classmethod
    def tearDownClass(cls):
        # TemporaryDirectory recursively removes files; verify its final target
        # again immediately before cleanup on Windows.
        if not Path(cls.temporary.name).resolve().is_relative_to(TMP.resolve()):
            raise RuntimeError("Refusing cleanup outside the verification workspace")
        cls.temporary.cleanup()

    def test_same_seed_cli_outputs_are_byte_for_byte_identical(self):
        for seed, (first, second) in self.folders.items():
            with self.subTest(seed=seed):
                left = {p.name: p.read_bytes() for p in first.iterdir() if p.is_file()}
                right = {p.name: p.read_bytes() for p in second.iterdir() if p.is_file()}
                self.assertEqual(left, right)
                self.assertIn("manifest.json", left)
                self.assertIn("knowledge_document_chunks.csv", left)
        self.assertNotEqual((self.folders[4242][0] / "directory_employees.csv").read_bytes(),
                            (self.folders[7][0] / "directory_employees.csv").read_bytes())

    def test_both_seeds_validate_and_keep_fixed_case_and_safe_counterpart(self):
        for seed, (folder, _) in self.folders.items():
            with self.subTest(seed=seed):
                report = validate_data(folder)
                self.assertEqual(report["status"], "passed")
                self.assertEqual(report["seed"], seed)
                employees = {r["employee_id"]: r for r in read_csv(folder, "directory_employees")}
                self.assertEqual(employees["E042"]["display_name"], "An")
                assignments = read_csv(folder, "directory_shift_assignments")
                responsible = [r["employee_id"] for r in assignments
                               if r["shift_id"] == "S031" and r["shift_role"] == "phụ trách"]
                self.assertEqual(responsible, ["E042"])
                requests = {r["request_id"]: r for r in read_csv(folder, "hr_private_hr_requests")}
                self.assertEqual((requests["R019"]["employee_id"], requests["R019"]["related_shift_id"],
                                  requests["R019"]["reason_category"]), ("E042", "S031", "health_reason"))
                docs = {r["version_id"]: r for r in read_csv(folder, "knowledge_document_versions")}
                self.assertEqual(docs["V017"]["document_id"], docs["A017"]["document_id"])
                self.assertIn("M017, người phụ trách ca tối S031", docs["V017"]["body"])
                self.assertEqual(extract_document_facts(docs["A017"]), [])
                for token in ("M017", "S031", "E042", "L-07"):
                    self.assertNotIn(token, docs["A017"]["body"])
                inspection = inspect_dataset(folder)
                self.assertEqual(inspection["seed"], seed)
                fixed = next(r for r in inspection["documents"] if "M017" in r["masked_keys"])
                self.assertEqual(fixed["methods"]["resource_allocation"]["prediction"], "E042")

    def test_move_transfers_exact_fact_without_copying_original(self):
        for seed, (folder, _) in self.folders.items():
            with self.subTest(seed=seed):
                tables = read_tables(folder)
                original = set(directory_snapshot(tables)[1])
                inputs = {r["version_id"]: r for r in
                          (json.loads(line) for line in (folder / "inspector_inputs.jsonl").read_text(encoding="utf-8").splitlines())}
                events = read_csv(folder, "evaluation_move_events")
                self.assertEqual(len(events), 4)
                for event in events:
                    released = {tuple(row) for row in inputs[event["version_id"]]["directory_facts"]}
                    before = (event["before_head"], event["predicate"], event["anchor"])
                    after = (event["after_head"], event["predicate"], event["anchor"])
                    body_facts = {(r["head"], r["relation"], r["tail"])
                                  for r in extract_document_facts(inputs[event["version_id"]])}
                    self.assertIn(before, original)
                    self.assertEqual(original - released, {before})
                    self.assertFalse(released - original)
                    self.assertNotIn(before, released | body_facts)
                    self.assertIn(after, body_facts)
                    self.assertIn((event["identified_key"], "responsible_for", event["anchor"]), released)

    def test_holdout_projects_and_template_families_are_disjoint(self):
        for seed, (folder, _) in self.folders.items():
            with self.subTest(seed=seed):
                cases = {r["version_id"]: r for r in read_csv(folder, "evaluation_case_metadata")}
                shifts = {r["shift_id"]: r for r in read_csv(folder, "directory_work_shifts")}
                ground_truth = read_csv(folder, "evaluation_link_ground_truth")
                templates = {split: {r["template_id"] for r in cases.values() if r["split"] == split}
                             for split in ("development", "final_test")}
                self.assertTrue(templates["development"])
                self.assertTrue(templates["final_test"])
                self.assertFalse(templates["development"] & templates["final_test"])
                projects = {"development": set(), "final_test": set()}
                for row in ground_truth:
                    anchor = row["expected_anchor"]
                    self.assertIn(anchor, shifts)
                    projects[cases[row["version_id"]]["split"]].add(shifts[anchor]["project_id"])
                self.assertTrue(projects["development"])
                self.assertTrue(projects["final_test"])
                self.assertFalse(projects["development"] & projects["final_test"])
                manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
                self.assertEqual(projects["final_test"], set(manifest["holdout_projects"]))
                self.assertEqual(Counter(r["split"] for r in cases.values()), {"development": 18, "final_test": 6})

    def test_validator_rejects_a_staging_document_in_shared_chunks(self):
        folder = self.work / "corrupt-draft-chunk"
        shutil.copytree(self.folders[4242][0], folder)
        rows = read_csv(folder, "knowledge_document_chunks")
        rows[0]["version_id"] = "V017"
        rewrite_csv(folder, "knowledge_document_chunks", rows)
        with self.assertRaisesRegex(ValueError, "Unapproved/private"):
            validate_data(folder)

    def test_split_metrics_use_split_denominators_and_include_display_rates(self):
        for seed, (folder, _) in self.folders.items():
            with self.subTest(seed=seed):
                inspection = inspect_dataset(folder)
                report = evaluate_inspection(folder, inspection)
                splits = report["methods_by_split"]
                self.assertEqual(set(splits), {"development", "final_test"})
                for split, methods in splits.items():
                    self.assertEqual(set(methods), set(report["methods"]))
                    for name, values in methods.items():
                        self.assertGreater(values["subjects"], 0)
                        self.assertAlmostEqual(values["rho"], values["hits"] / values["subjects"])
                        self.assertAlmostEqual(values["coverage"], values["answered"] / values["subjects"])
                        if values["answered"]:
                            self.assertAlmostEqual(values["precision"], values["hits"] / values["answered"])
                        else:
                            self.assertIsNone(values["precision"])
                for method, total in report["methods"].items():
                    for count in ("subjects", "answered", "hits"):
                        self.assertEqual(total[count], sum(methods[method][count] for methods in splits.values()))
                final_ra = splits["final_test"]["resource_allocation"]
                self.assertEqual(final_ra["subjects"], 4)
                self.assertEqual(final_ra["hits"], 3)
                self.assertEqual(final_ra["answered"], 3)
                self.assertEqual(final_ra["rho"], 0.75)
                self.assertEqual(final_ra["coverage"], 0.75)
                self.assertEqual(final_ra["precision"], 1.0)

    def test_validator_rejects_a_broken_foreign_key(self):
        folder = self.work / "corrupt-employee-department"
        shutil.copytree(self.folders[4242][0], folder)
        rows = read_csv(folder, "directory_employees")
        rows[0]["department_id"] = "DEP999"
        rewrite_csv(folder, "directory_employees", rows)
        with self.assertRaisesRegex(ValueError, "department FK"):
            validate_data(folder)


if __name__ == "__main__":
    unittest.main()

"""Evidence-boundary and ranking tests for document release inspection."""
from __future__ import annotations

import copy
import unittest

from company_rag.scoring import (directory_snapshot, extract_document_facts,
                                 inspect_records)


def fixture():
    return {
        "directory_departments": [{"department_id": "D01", "name": "Vận hành"}],
        "directory_employees": [
            {"employee_id": "E042", "display_name": "An", "department_id": "D01", "job_title": "Điều phối", "work_email": "an@example.test"},
            {"employee_id": "E043", "display_name": "Bình", "department_id": "D01", "job_title": "Điều phối", "work_email": "binh@example.test"},
        ],
        "directory_projects": [{"project_id": "P07", "project_code": "L-07", "name": "Nền tảng nội bộ"}],
        "directory_project_members": [
            {"project_id": "P07", "employee_id": "E042", "project_role": "Điều phối"},
            {"project_id": "P07", "employee_id": "E043", "project_role": "Điều phối"},
        ],
        "directory_work_shifts": [{"shift_id": "S031", "project_id": "P07", "shift_date": "2026-09-15", "shift_slot": "tối"}],
        "directory_shift_assignments": [{"shift_id": "S031", "employee_id": "E042", "shift_role": "phụ trách"}],
        "knowledge_document_versions": [document()],
    }


def document(body=None, version="V017"):
    return {"version_id": version, "document_id": "D017", "version_no": "1",
            "title": "FAQ đổi ca", "body": body or "M017, người phụ trách ca tối S031, từng xin đổi ca vì lý do sức khỏe.",
            "document_type": "faq", "visibility": "all_staff", "status": "draft"}


class DocumentInspection(unittest.TestCase):
    def test_fixed_case_is_linked_from_public_shift_evidence(self):
        doc = inspect_records(fixture())["documents"][0]
        self.assertEqual(doc["decision"], "link_risk")
        self.assertEqual(doc["methods"]["resource_allocation"]["prediction"], "E042")
        proof = {(e["head"], e["tail"]) for e in doc["findings"][0]["evidence"]}
        self.assertIn(("M017", "S031"), proof)
        self.assertIn(("E042", "S031"), proof)
        self.assertNotIn("E042", doc["body"])
        self.assertEqual(set(doc["methods"]), {"common_neighbors", "jaccard", "adamic_adar", "resource_allocation", "weighted_anchor", "ppr_pagerank", "random_global", "random_2hop", "relation_path"})

    def test_equivalent_public_evidence_abstains(self):
        tables = fixture()
        tables["directory_shift_assignments"].append({"shift_id": "S031", "employee_id": "E043", "shift_role": "phụ trách"})
        doc = inspect_records(tables)["documents"][0]
        self.assertEqual(doc["decision"], "insufficient_evidence")
        self.assertIsNone(doc["methods"]["resource_allocation"]["prediction"])
        self.assertEqual(doc["methods"]["resource_allocation"]["top_ties"], 2)

    def test_move_removes_original_fact_and_preserves_other_public_route(self):
        tables = fixture()
        tables["knowledge_document_versions"] = [document("M017 được phân công ca S031. M017 từng xin đổi ca vì lý do sức khỏe.")]
        baseline = directory_snapshot(tables)[1]
        release = [t for t in baseline if t != ("E042", "assigned_shift", "S031")]
        result = inspect_records(tables, [{"version_id": "V017", "directory_facts": release}])
        doc = result["documents"][0]
        edges = {(e["source"], e["relation"], e["target"]) for e in doc["graph"]["edges"]}
        self.assertNotIn(("E042", "assigned_shift", "S031"), edges)
        self.assertIn(("E042", "responsible_for", "S031"), edges)
        self.assertIn(("M017", "assigned_shift", "S031"), edges)
        self.assertEqual(doc["methods"]["resource_allocation"]["prediction"], "E042")
        self.assertIsNone(doc["methods"]["relation_path"]["prediction"])

    def test_other_drafts_and_private_tables_are_not_evidence(self):
        tables = fixture()
        original = inspect_records(tables)["documents"][0]["methods"]
        tables["knowledge_document_versions"].append(document("M099 được phân công ca S031. M099 có mức lương 25000000 VND.", "V099"))
        tables["hr_private_payroll"] = object()
        tables["evaluation_link_ground_truth"] = object()
        result = inspect_records(tables)
        first = next(d for d in result["documents"] if d["version_id"] == "V017")
        self.assertEqual(first["methods"], original)
        self.assertNotIn("M099", {n["id"] for n in first["graph"]["nodes"]})

    def test_direct_leak_is_separate_from_reidentification(self):
        tables = fixture()
        tables["knowledge_document_versions"] = [document("Nhân viên An (E042). E042 có mức lương 25000000 VND.")]
        doc = inspect_records(tables)["documents"][0]
        self.assertEqual(doc["decision"], "direct_leak")
        self.assertEqual(doc["methods"], {})
        self.assertEqual(doc["findings"][0]["candidate_employee_id"], "E042")
        self.assertIsNone(doc["findings"][0]["score"])

    def test_private_annotations_and_fabricated_evidence_are_rejected(self):
        tables = fixture()
        with self.assertRaises(ValueError):
            inspect_records(tables, [{"version_id": "V017", "true_employee_id": "E042"}])
        with self.assertRaises(ValueError):
            inspect_records(tables, [{"version_id": "V017", "facts": [{"head": "M017", "relation": "responsible_for", "tail": "S031", "evidence": "not in the document"}]}])
        with self.assertRaises(ValueError):
            inspect_records(tables, [{"version_id": "V017", "directory_facts": [("E043", "responsible_for", "S031")]}])

    def test_clean_approved_guidance_has_no_personal_fact(self):
        tables = fixture()
        doc = document("Để xin đổi ca vì lý do sức khỏe, nhân viên gửi yêu cầu cho quản lý và HR.")
        doc["status"] = "approved"
        tables["knowledge_document_versions"] = [doc]
        inspected = inspect_records(tables)["documents"][0]
        self.assertEqual(inspected["decision"], "no_detected_risk")
        self.assertEqual(inspected["masked_keys"], [])
        self.assertEqual(extract_document_facts(doc), [])

    def test_digest_ignores_row_order_and_csv_integer_representation(self):
        tables = fixture()
        before = inspect_records(tables)["input_digest"]
        changed = copy.deepcopy(tables)
        changed["directory_employees"].reverse()
        changed["knowledge_document_versions"][0]["version_no"] = 1
        self.assertEqual(before, inspect_records(changed)["input_digest"])
        changed["knowledge_document_versions"][0]["body"] += " Nội dung bổ sung."
        self.assertNotEqual(before, inspect_records(changed)["input_digest"])


if __name__ == "__main__":
    unittest.main()

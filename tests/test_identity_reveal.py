"""Opt-in identity presentation cannot alter public scoring or cross snapshots."""
import hashlib
import csv
import io
import json
from pathlib import Path
import tempfile
import unittest

from fastapi.testclient import TestClient

from audit_demo.app import create_app
from audit_demo.service import AuditService
from test_audit_demo import (A, B, C, CM, D, T1, T2, T3, DATASET, fixture_catalog,
                             forbid_private_reads, public_fixture, write_json)


class IdentityRevealHTTP(unittest.TestCase):
    def setUp(self):
        catalog = fixture_catalog()
        catalog.start()
        self.addCleanup(catalog.stop)
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        public_fixture(self.root)
        self.service = AuditService(root=self.root)
        self.client = TestClient(create_app(service=self.service))
        self.folder = self.root / f"data/demo/{DATASET}"
        graph_hash = self.service.load(DATASET, "15").graph_hash
        self.path = self.root / "data/private/presentation/identities.json"
        self.package = {"version": 1, "datasets": {DATASET: {
            "names": {A: "Tên gốc A", B: "Tên gốc B", D: "Tên ngoài phạm vi"},
            "answers": {T1: A, T2: B, T3: A, CM: C}, "snapshots": {"15": graph_hash},
            "manifest_sha256": hashlib.sha256((self.folder / "manifest.json").read_bytes()).hexdigest(),
        }}}
        write_json(self.path, self.package)
        self.query = {"dataset": DATASET, "corpus": "15", "target": T1, "method": "resource_allocation"}

    def tearDown(self):
        self.client.close()
        self.temp.cleanup()

    def reveal(self, **changes):
        return self.client.post("/api/explorer/reveal", json={**self.query, **changes})

    def test_reveal_returns_real_mapping_and_separate_selected_candidate_result(self):
        before = self.client.get("/api/explorer", params=self.query).json()
        response = self.reveal(candidate=B)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.headers["cache-control"], "no-store")
        result = response.json()
        self.assertEqual(result["name"], "Tên gốc A")
        self.assertEqual(result["labels"][T1], "Tên gốc A")
        self.assertTrue(result["prediction_correct"])
        self.assertFalse(result["selected_correct"])
        self.assertNotIn("answers", result)
        self.assertEqual(before, self.client.get("/api/explorer", params=self.query).json())
        self.assertNotIn("Tên gốc", json.dumps(before, ensure_ascii=False))

    def test_correctness_filters_partition_predictions_before_pagination_and_csv(self):
        for method in ("resource_allocation", "random_global"):
            query = {"dataset": DATASET, "corpus": "15", "subject_type": "employee", "method": method, "sort": "id"}
            original = self.client.get("/api/audit", params=query).json()
            answers = self.package["datasets"][DATASET]["answers"]
            totals = []
            for correctness in ("correct", "incorrect"):
                expected = [row["target"] for row in original["rows"] if row["prediction"] is not None
                            and (row["prediction"] == answers[row["target"]]) == (correctness == "correct")]
                response = self.client.get("/api/audit", params={**query, "correctness": correctness, "page_size": 1})
                self.assertEqual(response.status_code, 200, response.text)
                filtered = response.json()
                self.assertEqual(response.headers["cache-control"], "no-store")
                self.assertEqual(filtered["total"], len(expected))
                self.assertEqual(filtered["metrics"], original["metrics"])
                all_targets = []
                for page in range(1, filtered["total_pages"] + 1):
                    data = self.client.get("/api/audit", params={**query, "correctness": correctness, "page_size": 1, "page": page}).json()
                    all_targets.extend(row["target"] for row in data["rows"])
                self.assertEqual(all_targets, expected)
                exported = self.client.get("/api/audit/export.csv", params={**query, "correctness": correctness})
                self.assertEqual(exported.status_code, 200, exported.text)
                csv_rows = list(csv.DictReader(io.StringIO(exported.text.lstrip('\ufeff'))))
                self.assertEqual([row["target"] for row in csv_rows], expected)
                self.assertNotIn("Tên gốc", exported.text)
                totals.append(filtered["total"])
            self.assertEqual(sum(totals), original["metrics"]["answered"])
            empty = self.client.get("/api/audit", params={**query, "correctness": "correct", "decision": "tie"}).json()
            self.assertEqual(empty["total"], 0)

    def test_correctness_filters_reject_unavailable_or_stale_answers(self):
        query = {"dataset": DATASET, "corpus": "15", "correctness": "correct"}
        self.assertEqual(self.client.get("/api/audit", params={**query, "correctness": "unknown"}).status_code, 422)
        self.assertEqual(self.client.get("/api/audit", params=query, headers={"Origin": "https://unrelated.example"}).status_code, 403)
        self.package["datasets"][DATASET]["snapshots"]["15"] = "0" * 64
        write_json(self.path, self.package)
        self.assertEqual(self.client.get("/api/audit", params=query).status_code, 409)
        self.path.unlink()
        self.assertEqual(self.client.get("/api/audit/export.csv", params=query).status_code, 409)
        with forbid_private_reads():
            self.assertEqual(self.client.get("/api/audit", params={**query, "correctness": "all"}).status_code, 200)

    def test_public_routes_never_read_mapping_even_after_reveal(self):
        self.assertEqual(self.reveal().status_code, 200)
        with forbid_private_reads():
            for path, params in (("/api/datasets", {}), ("/api/explorer", self.query),
                                 ("/api/audit", {"dataset": DATASET}),
                                 ("/api/audit/export.csv", {"dataset": DATASET})):
                response = self.client.get(path, params=params)
                self.assertEqual(response.status_code, 200, response.text)
                self.assertNotIn("Tên gốc", response.text)

    def test_abstention_is_not_reported_as_a_wrong_prediction(self):
        result = self.reveal(target=T2).json()
        self.assertIsNone(result["prediction"])
        self.assertIsNone(result["prediction_correct"])
        self.assertEqual(result["name"], "Tên gốc B")

    def test_matching_uses_identifiers_even_when_names_are_identical(self):
        self.package["datasets"][DATASET]["names"][B] = "Tên gốc A"
        write_json(self.path, self.package)
        result = self.reveal(candidate=B).json()
        self.assertFalse(result["selected_correct"])

    def test_missing_name_uses_no_invented_identity(self):
        del self.package["datasets"][DATASET]["names"][A]
        write_json(self.path, self.package)
        result = self.reveal().json()
        self.assertIsNone(result["name"])
        self.assertNotIn(T1, result["labels"])
        self.assertTrue(result["prediction_correct"])

    def test_stale_graph_or_release_is_rejected(self):
        self.package["datasets"][DATASET]["snapshots"]["15"] = "0" * 64
        write_json(self.path, self.package)
        self.assertEqual(self.reveal().status_code, 409)
        self.package["datasets"][DATASET]["snapshots"]["15"] = self.service.load(DATASET, "15").graph_hash
        write_json(self.path, self.package)
        write_json(self.folder / "manifest.json", {"release_id": "different_release"})
        self.assertEqual(self.reveal().status_code, 409)

    def test_missing_package_and_bad_target_do_not_expose_private_details(self):
        self.path.unlink()
        response = self.reveal()
        self.assertEqual(response.status_code, 409)
        self.assertNotIn(str(self.root), response.text)
        self.assertEqual(self.reveal(target="../../private").status_code, 404)
        self.assertEqual(self.reveal(candidate="UNKNOWN").status_code, 422)
        self.assertNotEqual(self.client.get("/api/explorer/reveal", params=self.query).status_code, 200)

    def test_cross_origin_and_remote_access_are_rejected(self):
        response = self.client.post("/api/explorer/reveal", json=self.query,
                                    headers={"Origin": "https://unrelated.example"})
        self.assertEqual(response.status_code, 403)
        response = self.client.post("/api/explorer/reveal", json=self.query,
                                    headers={"Host": "unrelated.example", "Origin": "http://unrelated.example"})
        self.assertEqual(response.status_code, 403)
        with TestClient(create_app(service=self.service), client=("192.0.2.1", 1234)) as remote:
            self.assertEqual(remote.post("/api/explorer/reveal", json=self.query).status_code, 403)


if __name__ == "__main__":
    unittest.main()

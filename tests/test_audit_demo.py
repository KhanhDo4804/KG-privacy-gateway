"""HTTP and evidence boundaries for the read-only Audit/Explorer application.

The fixture is deliberately tiny: one unique answer, one positive tie and one
zero-signal employee. Its cached scores are made from the public graph, and a
private-file trap checks that serving the application never needs the vault.
"""
from __future__ import annotations

from collections import Counter
from contextlib import contextmanager
import csv
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from audit_demo.app import create_app
from audit_demo.service import AuditService, DATASET_SPECS
from risk_engine.scoring import METHODS, predict_corpus


ROOT = Path(__file__).resolve().parents[1]
DATASET = "audit_test_fixture"
T1, T2, T3 = [f"EMP_M_{i:016X}" for i in (1, 2, 3)]
A, B, D = [f"EMP_I_{i:016X}" for i in (11, 12, 13)]
CM, C = "CON_M_0000000000000021", "CON_I_0000000000000022"
X, Y, O = "PRJ_0000000000000031", "ACT_0000000000000032", "ORG_0000000000000033"
Z, U, V = [f"VAL_{i:016X}" for i in (41, 42, 43)]


def fixture_catalog():
    return patch.dict(DATASET_SPECS, {DATASET: {
        "label": "Bộ kiểm thử", "description": "Đồ thị tổng hợp nhỏ",
        "relative": f"data/demo/{DATASET}", "types": ("employee", "contract"),
        "corpora": ("00", "15"),
    }})


def write_json(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False) + "\n", encoding="utf-8")


def write_jsonl(path: Path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")


def public_fixture(root: Path, extra_context: int = 0):
    def node(key, kind, role="identified", label=None):
        return {"id": key, "type": kind, "key_role": role, "label": label or key}

    entities = [*[node(key, "employee", "masked") for key in (T1, T2, T3)],
                *[node(key, "employee") for key in (A, B, D)], node(CM, "contract", "masked"),
                node(C, "contract"), node(X, "project", label="Dự án chung"),
                node(Y, "activity"), node(O, "customer"),
                node(Z, "money", "value", "Money:VND:20000000"),
                node(U, "money", "value", "Money:VND:30000000"),
                node(V, "money", "value", "Money:VND:100000000")]
    triples = [(T1, "monthly_salary", Z), (T1, "works_on_project", X),
               (A, "leads_project", X), (B, "works_on_project", X),
               (T1, "attends_meeting", Y), (A, "chairs_meeting", Y),
               (T2, "monthly_salary", Z), (T2, "works_on_project", X),
               (T3, "monthly_salary", U), (CM, "contract_value", V),
               (C, "contract_for_customer", O)]
    for index in range(extra_context):
        key = f"PRJ_{index + 100:016X}"
        entities.append(node(key, "project", label=f"Ngữ cảnh {index}"))
        triples.append((T1, "works_on_project", key))
    subjects = [{"masked_key": target, "subject_type": "employee"} for target in (T1, T2, T3)]
    subjects.append({"masked_key": CM, "subject_type": "contract"})
    public = {"entities": entities, "triples": triples, "subjects": subjects,
              "candidates": {"employee": [A, B, D], "contract": [C]}}
    for rate in ("00", "15"):
        folder = root / f"data/demo/{DATASET}/corpora/{rate}"
        folder.mkdir(parents=True, exist_ok=True)
        write_jsonl(folder / "entities.jsonl", entities)
        write_json(folder / "subjects.json", subjects)
        write_json(folder / "candidates.json", public["candidates"])
        (folder / "triples.tsv").write_text("".join("\t".join(row) + "\n" for row in triples), encoding="utf-8")
        predictions, _ = predict_corpus(public, 4242, rate)
        write_jsonl(folder / "attacks.jsonl", predictions)
        metrics = {}
        for kind in ("employee", "contract"):
            selected = [row for row in predictions if row["subject_type"] == kind]
            methods = {}
            for method in METHODS:
                answered = sum(row["methods"][method]["prediction"] is not None for row in selected)
                methods[method] = {"hits": 0, "answered": answered, "abstained": len(selected) - answered,
                                   "coverage": answered / len(selected), "rho": 0.0,
                                   "precision": 0.0 if answered else None, "mrr": None}
            metrics[kind] = {"subjects": len(selected), "candidate_count": len(public["candidates"][kind]), "methods": methods}
        write_json(folder / "attacks_summary.json", {"dataset": DATASET, "corpus": rate,
                   "by_subject_type": metrics, "llm_agent": "pending"})
        write_json(folder / "summary.json", {"dataset": DATASET, "corpus": rate,
                   "nodes": len(entities), "triples": len(triples), "subjects": {"employee": 3, "contract": 1},
                   "candidate_counts": {"employee": 3, "contract": 1}, "relation_counts": dict(Counter(row[1] for row in triples))})
    write_json(root / f"data/demo/{DATASET}/manifest.json", {"dataset": DATASET, "release_id": "fixture_release",
               "schema_version": "1.1.0", "corpora": {"00": {}, "15": {}}})
    graph_sha256 = hashlib.sha256((root / f"data/demo/{DATASET}/corpora/15/triples.tsv").read_bytes()).hexdigest()
    write_json(root / "data/presentation/audit_cases.json", {
        "version": "1.0", "selection_note": "Ca được chuẩn bị; không đại diện toàn bộ dữ liệu.",
        "cases": [{"id": "fixture", "title": "Hai ngữ cảnh", "dataset": DATASET, "corpus": "15",
                   "target": T1, "method": "resource_allocation", "description": "Dự án và hoạt động chung", "tag": "prepared"}],
        "annotations": [{"dataset": DATASET, "corpus": "15", "target": T1, "graph_sha256": graph_sha256,
                         "moved_triples": [[T1, "works_on_project", X]]}],
    })
    write_json(root / "data/private/do_not_read.json", {"truth": "PRIVATE_PERSON_MARKER"})
    return public


@contextmanager
def forbid_private_reads():
    original = Path.open

    def guarded(path, *args, **kwargs):
        parts = [part.lower() for part in Path(path).parts]
        if any(parts[i:i + 2] == ["data", "private"] for i in range(len(parts) - 1)):
            raise AssertionError("Runtime attempted to read a private source")
        return original(path, *args, **kwargs)

    with patch.object(Path, "open", guarded):
        yield


class AuditHTTP(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        catalog = fixture_catalog()
        catalog.start()
        cls.addClassCleanup(catalog.stop)
        cls.temp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temp.name)
        cls.public = public_fixture(cls.root)
        cls.service = AuditService(root=cls.root)
        cls.client = TestClient(create_app(service=cls.service, web_dir=cls.root / "no_build"))

    @classmethod
    def tearDownClass(cls):
        cls.client.close()
        cls.temp.cleanup()

    def audit(self, **kwargs):
        query = {"dataset": DATASET, "corpus": "15", "subject_type": "employee", "method": "resource_allocation"}
        query.update(kwargs)
        response = self.client.get("/api/audit", params=query)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def explorer(self, **kwargs):
        query = {"dataset": DATASET, "corpus": "15", "target": T1, "method": "resource_allocation"}
        query.update(kwargs)
        response = self.client.get("/api/explorer", params=query)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def test_audit_distinguishes_unique_prediction_tie_and_no_signal(self):
        result = self.audit()
        by_target = {row["target"]: row for row in result["rows"]}
        self.assertEqual(set(by_target), {T1, T2, T3})
        self.assertEqual(by_target[T1]["prediction"], A)
        self.assertEqual(by_target[T1]["decision"], "predicted")
        self.assertEqual(by_target[T2]["decision"], "tie")
        self.assertIsNone(by_target[T2]["prediction"])
        self.assertEqual(by_target[T3]["decision"], "no_signal")
        self.assertIsNone(by_target[T3]["prediction"])
        self.assertEqual(result["metrics"]["subjects"], 3)
        self.assertEqual(result["metrics"]["answered"], 1)
        self.assertEqual(result["metrics"]["abstained"], 2)

    def test_filters_pagination_and_subject_types_stay_consistent(self):
        result = self.audit(decision="predicted", q=T1[-4:], page_size=1)
        self.assertEqual(result["total"], 1)
        self.assertEqual(result["rows"][0]["target"], T1)
        self.assertEqual(result["metrics"]["subjects"], 3, "Summary must describe its full selected subject type")
        full = self.audit(sort="id", page_size=1)
        second = self.audit(sort="id", page_size=1, page=2)
        self.assertEqual(full["total"], 3)
        self.assertEqual(full["total_pages"], 3)
        self.assertNotEqual(full["rows"][0]["target"], second["rows"][0]["target"])
        contract = self.audit(subject_type="contract")
        self.assertEqual(contract["total"], 1)
        self.assertEqual(contract["rows"][0]["target"], CM)

    def test_explorer_has_exact_public_RA_anchors_and_only_actual_edges(self):
        result = self.explorer()
        anchors = {row["id"]: row for row in result["evidence"]["anchors"]}
        self.assertEqual(set(anchors), {X, Y})
        self.assertEqual(anchors[X]["degree"], 4)
        self.assertAlmostEqual(anchors[X]["contribution"], .25)
        self.assertAlmostEqual(anchors[Y]["contribution"], .5)
        self.assertEqual(result["selected_candidate"], A)
        actual = set(self.public["triples"])
        shown = result["graph"]
        ids = {node["id"] for node in shown["nodes"]}
        self.assertIn(T1, ids)
        self.assertIn(A, ids)
        for edge in shown["edges"]:
            self.assertIn((edge["source"], edge["relation"], edge["target"]), actual)
            self.assertIn(edge["source"], ids)
            self.assertIn(edge["target"], ids)
        self.assertEqual(len(shown["edges"]), len({edge["id"] for edge in shown["edges"]}))
        self.assertEqual(result["llm"]["status"], "pending")

    def test_isolated_candidate_can_be_inspected_but_wrong_type_is_rejected(self):
        result = self.explorer(candidate=D)
        self.assertEqual(result["selected_candidate"], D)
        self.assertEqual(result["evidence"]["anchors"], [])
        invalid = self.client.get("/api/explorer", params={"dataset": DATASET, "corpus": "15", "target": T1,
                                                         "method": "resource_allocation", "candidate": C})
        self.assertIn(invalid.status_code, (400, 404, 422))
        self.assertNotIn("PRIVATE_PERSON_MARKER", invalid.text)

    def test_runtime_never_reads_private_sources_and_never_returns_per_person_truth(self):
        # Recreate the service inside the guard so cache initialization is covered.
        with forbid_private_reads():
            client = TestClient(create_app(service=AuditService(root=self.root), web_dir=self.root / "no_build"))
            try:
                responses = [client.get("/api/datasets"),
                             client.get("/api/audit", params={"dataset": DATASET, "corpus": "15"}),
                             client.get("/api/explorer", params={"dataset": DATASET, "corpus": "15", "target": T1}),
                             client.get("/api/cases", params={"dataset": DATASET, "corpus": "15"})]
                for response in responses:
                    self.assertEqual(response.status_code, 200, response.text)
                    self.assertNotIn("PRIVATE_PERSON_MARKER", response.text)
                    self.assertNotIn('"truth"', response.text)
                    self.assertNotIn('"evaluation"', response.text)
                    self.assertNotIn('"source_id"', response.text)
                    self.assertNotIn(str(self.root), response.text)
            finally:
                client.close()

    def test_prepared_annotations_only_mark_existing_after_move_facts(self):
        result = self.explorer()
        marked = [edge for edge in result["graph"]["edges"] if edge["misfiled"]]
        self.assertEqual([(edge["source"], edge["relation"], edge["target"]) for edge in marked],
                         [(T1, "works_on_project", X)])
        other = self.explorer(target=T2)
        self.assertFalse(any(edge["misfiled"] for edge in other["graph"]["edges"]))
        package_path = self.root / "data/presentation/audit_cases.json"
        original = package_path.read_bytes()
        try:
            package = json.loads(original)
            package["annotations"][0]["graph_sha256"] = "0" * 64
            write_json(package_path, package)
            stale = self.explorer()
            self.assertFalse(any(edge["misfiled"] for edge in stale["graph"]["edges"]),
                             "An annotation for another graph must not color the current graph")
        finally:
            package_path.write_bytes(original)

    def test_changed_cache_hash_is_rejected_even_after_the_graph_was_loaded(self):
        self.audit()
        path = self.root / f"data/demo/{DATASET}/corpora/15/attacks_summary.json"
        original = path.read_bytes()
        try:
            summary = json.loads(original)
            summary["graph_sha256"] = "0" * 64
            write_json(path, summary)
            response = self.client.get("/api/audit", params={"dataset": DATASET, "corpus": "15"})
            self.assertEqual(response.status_code, 409)
            self.assertNotIn(str(self.root), response.text)
        finally:
            path.write_bytes(original)

    def test_invalid_selection_and_path_like_ids_fail_safely(self):
        for query in ({"dataset": "../../private"}, {"corpus": "../../private"},
                      {"method": "unknown"}, {"subject_type": "unknown"}, {"decision": "unknown"}):
            params = {"dataset": DATASET, "corpus": "15", **query}
            response = self.client.get("/api/audit", params=params)
            self.assertIn(response.status_code, (400, 404, 422))
            self.assertNotIn(str(self.root), response.text)
        for params in ({"page": 0}, {"page_size": -1}, {"page_size": 99999}):
            response = self.client.get("/api/audit", params={"dataset": DATASET, "corpus": "15", **params})
            self.assertEqual(response.status_code, 422)
        self.assertIn(self.client.get("/api/explorer", params={"dataset": DATASET, "corpus": "15", "target": "missing"}).status_code,
                      (400, 404, 422))

    def test_csv_exports_all_filtered_rows_and_no_private_columns(self):
        response = self.client.get("/api/audit/export.csv", params={"dataset": DATASET, "corpus": "15",
                                   "method": "resource_allocation", "subject_type": "employee", "decision": "tie"})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIn("attachment", response.headers["content-disposition"])
        rows = list(csv.DictReader(io.StringIO(response.content.decode("utf-8-sig"))))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["target"], T2)
        self.assertNotIn("truth", rows[0])
        self.assertNotIn("hit", rows[0])

    def test_high_degree_target_produces_bounded_graph_with_explicit_truncation(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            public = public_fixture(root, extra_context=90)
            client = TestClient(create_app(service=AuditService(root=root), web_dir=root / "no_build"))
            try:
                response = client.get("/api/explorer", params={"dataset": DATASET, "corpus": "15", "target": T1})
                self.assertEqual(response.status_code, 200, response.text)
                result = response.json()
                self.assertTrue(result["graph_counts"]["truncated"])
                self.assertLessEqual(len(result["graph"]["nodes"]), 60)
                self.assertLessEqual(len(result["graph"]["edges"]), 100)
                self.assertEqual(result["graph_counts"]["shown_nodes"], len(result["graph"]["nodes"]))
                self.assertEqual(result["graph_counts"]["shown_edges"], len(result["graph"]["edges"]))
                self.assertIn(A, {node["id"] for node in result["graph"]["nodes"]})
                actual = set(public["triples"])
                for edge in result["graph"]["edges"]:
                    self.assertIn((edge["source"], edge["relation"], edge["target"]), actual)
            finally:
                client.close()

    def test_csv_escapes_an_untrusted_node_id_as_text(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            public_fixture(root)
            folder = root / f"data/demo/{DATASET}/corpora/15"
            # Exercise the HTTP export, not just the escaping helper: imported
            # public node identifiers must not become spreadsheet expressions.
            dangerous = "=1+1"
            for path in folder.iterdir():
                if path.suffix in {".json", ".jsonl", ".tsv"}:
                    path.write_text(path.read_text(encoding="utf-8").replace(T1, dangerous), encoding="utf-8")
            client = TestClient(create_app(service=AuditService(root=root), web_dir=root / "no_build"))
            try:
                response = client.get("/api/audit/export.csv", params={"dataset": DATASET, "corpus": "15", "q": dangerous})
                self.assertEqual(response.status_code, 200, response.text)
                rows = list(csv.DictReader(io.StringIO(response.content.decode("utf-8-sig"))))
                self.assertEqual(len(rows), 1)
                self.assertEqual(rows[0]["target"], "'" + dangerous)
            finally:
                client.close()

    def test_fb15k_public_schema_uses_person_candidates_and_string_subjects(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            public_fixture(root)
            source = root / f"data/demo/{DATASET}/corpora/15"
            target = root / "data/demo/corpora/15"
            target.mkdir(parents=True)
            rename = {key: key.replace("EMP_M_", "MASK_").replace("EMP_I_", "IND_") for key in (T1, T2, T3, A, B, D)}

            def convert(value):
                if isinstance(value, str):
                    return rename.get(value, value)
                if isinstance(value, list):
                    return [convert(item) for item in value]
                if isinstance(value, dict):
                    return {key: convert(item) for key, item in value.items()}
                return value

            entities = [json.loads(line) for line in (source / "entities.jsonl").read_text(encoding="utf-8").splitlines()]
            write_jsonl(target / "entities.jsonl", [{"id": rename.get(row["id"], row["id"]),
                        "label": rename.get(row["label"], row["label"]),
                        "kind": "masked_person" if row["id"] in (T1, T2, T3) else
                                "person" if row["id"] in (A, B, D) else "entity"} for row in entities])
            write_json(target / "subjects.json", [rename[key] for key in (T1, T2, T3)])
            predictions = [json.loads(line) for line in (source / "attacks.jsonl").read_text(encoding="utf-8").splitlines()]
            write_jsonl(target / "attacks.jsonl", [convert(row) for row in predictions if row["target"] != CM])
            raw = (source / "triples.tsv").read_text(encoding="utf-8")
            for old, new in rename.items():
                raw = raw.replace(old, new)
            (target / "triples.tsv").write_text(raw, encoding="utf-8")
            old_summary = json.loads((source / "attacks_summary.json").read_text(encoding="utf-8"))
            write_json(target / "summary.json", {"subjects": 3, "candidate_count": 3,
                       "methods": old_summary["by_subject_type"]["employee"]["methods"]})
            write_json(root / "data/demo/manifest.json", {"corpora": {"15": {
                       "demo_sha256": hashlib.sha256((target / "triples.tsv").read_bytes()).hexdigest()}}})
            client = TestClient(create_app(service=AuditService(root=root), web_dir=root / "no_build"))
            try:
                response = client.get("/api/audit", params={"dataset": "fb15k_237", "corpus": "15", "subject_type": "person"})
                self.assertEqual(response.status_code, 200, response.text)
                result = response.json()
                self.assertEqual(result["context"]["candidate_count"], 3)
                self.assertEqual(result["rows"][0]["target"], rename[T1])
                self.assertEqual(result["rows"][0]["prediction"], rename[A])
                self.assertEqual({row["subject_type"] for row in result["rows"]}, {"person"})
            finally:
                client.close()


class PublishedCacheIntegrity(unittest.TestCase):
    def setUp(self):
        catalog = fixture_catalog()
        catalog.start()
        self.addCleanup(catalog.stop)
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        public_fixture(self.root)
        self.release = self.root / f"data/demo/{DATASET}"
        self.folder = self.release / "corpora/15"
        self.manifest_path = self.release / "attacks_manifest.json"
        self.manifest = {"files": {
            f"corpora/{rate}/{name}": hashlib.sha256((self.release / f"corpora/{rate}/{name}").read_bytes()).hexdigest()
            for rate in ("00", "15") for name in ("attacks.jsonl", "attacks_summary.json")}}
        write_json(self.manifest_path, self.manifest)
        self.client = TestClient(create_app(service=AuditService(root=self.root), web_dir=self.root / "no_build"))
        self.query = {"dataset": DATASET, "corpus": "15", "subject_type": "employee"}

    def tearDown(self):
        self.client.close()
        self.temp.cleanup()

    def test_modified_prediction_cache_is_rejected_after_initial_load(self):
        self.assertEqual(self.client.get("/api/audit", params=self.query).status_code, 200)
        path = self.folder / "attacks.jsonl"
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        row = next(row for row in rows if row["target"] == T1)
        row["methods"]["resource_allocation"]["prediction"] = B
        write_jsonl(path, rows)
        response = self.client.get("/api/audit", params=self.query)
        self.assertEqual(response.status_code, 409, response.text)
        self.assertNotIn(str(self.root), response.text)

    def test_manifest_change_invalidates_cache_and_modified_metrics_are_rejected(self):
        self.assertEqual(self.client.get("/api/audit", params=self.query).status_code, 200)
        # Only manifest bytes change: this must invalidate the in-memory corpus.
        invalid = json.loads(json.dumps(self.manifest))
        invalid["files"]["corpora/15/attacks_summary.json"] = "0" * 64
        write_json(self.manifest_path, invalid)
        response = self.client.get("/api/audit", params=self.query)
        self.assertEqual(response.status_code, 409, response.text)
        write_json(self.manifest_path, self.manifest)
        self.assertEqual(self.client.get("/api/audit", params=self.query).status_code, 200)
        path = self.folder / "attacks_summary.json"
        summary = json.loads(path.read_text(encoding="utf-8"))
        summary["by_subject_type"]["employee"]["methods"]["resource_allocation"]["hits"] = 999
        write_json(path, summary)
        response = self.client.get("/api/audit", params=self.query)
        self.assertEqual(response.status_code, 409, response.text)
        self.assertNotIn(str(self.root), response.text)


class PreparedPublicCases(unittest.TestCase):
    def test_real_case_annotations_belong_to_their_release_and_export_no_answer_fields(self):
        path = ROOT / "data/presentation/audit_cases.json"
        if not path.exists():
            self.skipTest("Offline presentation cases have not been prepared")
        package = json.loads(path.read_text(encoding="utf-8"))
        for case in package["cases"]:
            self.assertIn(case["dataset"], DATASET_SPECS)
        serialized = json.dumps(package)
        for key in ("truth", "identified_key", "source_id", "evaluation", "before_triple"):
            self.assertNotIn(f'"{key}"', serialized)
        by_release = {}
        for annotation in package["annotations"]:
            dataset, corpus = annotation["dataset"], annotation["corpus"]
            key = (dataset, corpus)
            if key not in by_release:
                self.assertIn(dataset, DATASET_SPECS)
                triples_path = ROOT / DATASET_SPECS[dataset]["relative"] / "corpora" / corpus / "triples.tsv"
                by_release[key] = {tuple(line.split("\t")) for line in triples_path.read_text(encoding="utf-8").splitlines()}
            for triple in annotation["moved_triples"]:
                self.assertIn(tuple(triple), by_release[key])
                self.assertEqual(triple[0], annotation["target"])


if __name__ == "__main__":
    unittest.main()

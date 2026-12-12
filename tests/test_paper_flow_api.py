import hashlib
import json
import math
from pathlib import Path
import tempfile
from typing import get_args
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from audit_demo.app import create_app
from audit_demo.paper_flow import DEMO_CASES, PROFILE_CASE, DemoMethod
from audit_demo.service import AuditService
from fb15k_demo.common import DEMO, read_json, triples


class PaperFlowHTTP(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.folder = root / "data/demo/paper_flow"
        self.folder.mkdir(parents=True)

        def publish(name, value):
            path = self.folder / name
            path.parent.mkdir(parents=True, exist_ok=True)
            raw = json.dumps(value).encode()
            path.write_bytes(raw)
            return {"file": name, "sha256": hashlib.sha256(raw).hexdigest()}

        self.positions = {"2": {"MASK_TEST": {"x": 1, "y": 0, "z": 1}},
                          "3": {"MASK_TEST": {"x": 2, "y": 3, "z": 4}}}
        layout = publish("layouts/sample.json", self.positions)
        overview = publish("overview.json", {"layout": layout})
        entry = publish("05/MASK_TEST.json", {"schema": "paper_flow_trace/1", "subgraph": {"layout": layout}})
        self.params = {"corpus": "05", "target": "MASK_TEST"}
        manifest = publish("manifest.json", {"overview": overview, "cases": [{**entry, **self.params}],
                           "selection": {}, "seed": 4242, "sampling_note": ""})
        pin = patch("audit_demo.paper_flow.MANIFEST_SHA256", manifest["sha256"])
        pin.start()
        self.addCleanup(pin.stop)
        self.summary = root / "data/demo/corpora/05/summary.json"
        self.summary.parent.mkdir(parents=True)
        self.summary.write_bytes(json.dumps({"subjects": 8, "scoring": "strict", "cache_sha256": "x" * 64,
                                             "methods": {"resource_allocation": {"hits": 1, "rho": 0.125,
                                                                                 "mrr": 0.2}}}).encode())
        summaries = patch.dict("audit_demo.paper_flow.SUMMARY_SHA256",
                               {"05": hashlib.sha256(self.summary.read_bytes()).hexdigest(), "15": "0" * 64},
                               clear=True)
        summaries.start()
        self.addCleanup(summaries.stop)
        app = create_app(service=AuditService(root=root))
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        self.remote = TestClient(app, base_url="http://127.0.0.1", client=("192.0.2.1", 9999))
        self.addCleanup(self.remote.close)

    def get(self, route, **params):
        return self.client.get("/api/paper-flow/" + route, params=params)

    def test_public_coordinates_and_allowlist(self):
        self.assertEqual(len(self.get("cases").json()["cases"]), 1)
        self.assertEqual(self.get("overview").json()["layout"]["positions"], self.positions)
        trace = self.get("trace", **self.params).json()
        self.assertEqual(trace["subgraph"]["layout"]["positions"], self.positions)
        for key in ("identified", "answers", "truth", "hit", "move_events"):
            self.assertNotIn(f'"{key}"', json.dumps(trace))
        for query in ({"corpus": "unknown", "target": "MASK_TEST"}, {"corpus": "05", "target": "../overview"}):
            self.assertEqual(self.get("trace", **query).status_code, 404)

    def test_each_response_verifies_its_full_hash_chain(self):
        for name, routes in (("manifest.json", ("cases", "overview", "trace")),
                             ("05/MASK_TEST.json", ("trace",)), ("overview.json", ("overview",)),
                             ("layouts/sample.json", ("trace", "overview"))):
            path = self.folder / name
            raw = path.read_bytes()
            for contents in (b"{}", None):
                if contents is None:
                    path.unlink()
                else:
                    path.write_bytes(contents)
                for route in routes:
                    with self.subTest(file=name, route=route, missing=contents is None):
                        response = self.get(route, **self.params)
                        self.assertEqual(response.status_code, 503)
                        self.assertNotIn(str(self.folder), response.json()["detail"])
                path.write_bytes(raw)

    def test_corpus_metrics_are_pinned_and_limited_to_release_corpora(self):
        body = self.get("metrics", corpus="05").json()
        self.assertEqual(body["methods"], {"resource_allocation": {"rho": 0.125, "hits": 1, "subjects": 8}})
        self.assertNotIn("cache_sha256", json.dumps(body))
        # "15" có mã ghim nhưng không có ca nào trong manifest; "../05" không có mã ghim.
        for corpus in ("15", "../05", "00"):
            self.assertEqual(self.get("metrics", corpus=corpus).status_code, 404)
        self.summary.write_bytes(b"{}")
        response = self.get("metrics", corpus="05")
        self.assertEqual(response.status_code, 503)
        self.assertNotIn(str(self.summary.parent), response.json()["detail"])

    def test_remote_reveal_remains_forbidden(self):
        response = self.remote.post("/api/explorer/reveal", json={
            **self.params, "dataset": "fb15k_237", "method": "resource_allocation"})
        self.assertEqual(response.status_code, 403)


@unittest.skipUnless((DEMO / "paper_flow/manifest.json").exists(), "Cần bản phát hành FB15k-237")
class LivePaperDemoHTTP(unittest.TestCase):
    def test_both_cases_and_live_scores_agree_with_public_baselines(self):
        folder = DEMO / "paper_flow"
        release = read_json(folder / "manifest.json")
        with TestClient(create_app()) as client:
            self.assertEqual(client.get("/api/paper-flow/demo").json()["case_id"], DEMO_CASES[0])
            self.assertEqual(client.get("/api/paper-flow/demo", params={"case_id": "../overview"}).status_code, 404)
            self.assertEqual(client.post("/api/paper-flow/demo/run", json={
                "case_id": "../overview", "method": "resource_allocation",
            }).status_code, 404)
            self.assertEqual(client.post("/api/paper-flow/demo/compare", json={
                "case_id": "../overview",
            }).status_code, 404)
            self.assertEqual(client.post("/api/paper-flow/demo/run", json={"method": "unknown"}).status_code, 422)
            for case_id, counts in zip(DEMO_CASES, ((7, 10, 19, 9), (2, 7, 24, 14)), strict=True):
                with self.subTest(case=case_id):
                    entry = PROFILE_CASE if case_id == PROFILE_CASE["id"] else next(
                        case for case in release["cases"] if case["id"] == case_id)
                    source = DEMO / "corpora" / entry["corpus"] / "attacks.jsonl"
                    with source.open(encoding="utf-8") as handle:
                        record = next(row for row in map(json.loads, handle) if row["target"] == entry["target"])
                    self.check_case(client, entry, record["methods"], counts)

    def check_case(self, client, entry, official, counts):
        params = {"case_id": entry["id"]}
        response = client.get("/api/paper-flow/demo", params=params)
        self.assertEqual(response.status_code, 200)
        demo = response.json()
        self.assertEqual(demo["case_id"], entry["id"])
        self.assertEqual((demo["corpus"], demo["target"]), (entry["corpus"], entry["target"]))
        self.assertEqual(tuple(item["id"] for item in demo["cases"]), DEMO_CASES)
        self.assertNotIn("methods", demo)
        candidates = set(demo["display"]["candidates"])
        self.assertEqual(len(candidates), 4)
        attributes = {(edge["source"], edge["relation"], edge["target"])
                      for edge in demo["attributes"]}
        self.assertEqual((len(demo["evolution"]["00"]), len(demo["evolution"][demo["corpus"]]),
                          len(demo["subgraph"]["edges"]), len(attributes)), counts)
        self.assertEqual(candidates, {endpoint for h, _, t in attributes for endpoint in (h, t)} & candidates)
        self.assertTrue(all(demo["target"] not in (h, t) for h, _, t in attributes))
        if entry["id"] == PROFILE_CASE["id"]:
            self.assertTrue(any(edge["source"] == "dyslexia" for edge in demo["evolution"]["00"]))
            self.assertTrue(any(edge["target"] == "Exeter" and "places_lived" in edge["relation"]
                                for edge in demo["evolution"][demo["corpus"]]))
            self.assertTrue(any("/education/" in relation for _, relation, _ in attributes))
            self.assertTrue(any(relation == "/people/person/profession" for _, relation, _ in attributes))
        for rate in ("00", demo["corpus"]):
            path = DEMO / "corpora" / rate / "triples.tsv"
            self.assertEqual({row for row in triples(path) if row in attributes}, attributes)
        comparison = client.post("/api/paper-flow/demo/compare", json=params)
        self.assertEqual(comparison.status_code, 200)
        self.assertEqual(comparison.headers["cache-control"], "no-store")
        self.assertEqual(comparison.json()["case_id"], entry["id"])
        methods = comparison.json()["methods"]
        self.assertEqual(set(methods), set(get_args(DemoMethod)))
        self.assertNotIn("move_events", comparison.text)
        for method in get_args(DemoMethod):
            with self.subTest(method=method):
                response = client.post("/api/paper-flow/demo/run", json={**params, "method": method})
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.headers["cache-control"], "no-store")
                body = response.json()
                final = body["final"]
                expected = official[method]
                self.assertEqual(methods[method]["final"], final)
                self.assertEqual(set(methods[method]["scores"]), candidates)
                self.assertNotIn("move_events", response.text)
                if method in ("random_global", "random_2hop"):
                    self.assertEqual(final, expected)
                    self.assertEqual(body["steps"], [{"population": expected["population"]}])
                    self.assertTrue(all(score is None for score in methods[method]["scores"].values()))
                    continue
                for field in ("prediction", "scored_candidates", "top_ties"):
                    self.assertEqual(final[field], expected[field])
                self.assertAlmostEqual(final["score_margin"], expected["score_margin"])
                for actual_row, expected_row in zip(final["ranking"], expected["ranking"], strict=True):
                    self.assertAlmostEqual(actual_row["score"], expected_row["score"])
                if method == "ppr_pagerank":
                    self.assertEqual([frame["iteration"] for frame in body["frames"]], list(range(1, 16)))
                    for frame in body["frames"]:
                        self.assertTrue(candidates <= set(frame["mass"]))
                        for node, mass in frame["mass"].items():
                            restart = 1 - body["alpha"] if node == demo["target"] else 0
                            self.assertAlmostEqual(mass, body["alpha"] * frame["incoming"][node] + restart)
                    for candidate, score in methods[method]["scores"].items():
                        self.assertEqual(score, body["frames"][-1]["mass"][candidate])
                    continue
                totals = {}
                for step in body["steps"]:
                    calculation = step["calculation"]
                    if calculation["kind"] == "allocation":
                        self.assertAlmostEqual(step["weight"], 1 / calculation["anchor_degree"])
                    elif calculation["kind"] == "adamic":
                        self.assertAlmostEqual(step["weight"], 1 / math.log(max(2, calculation["anchor_degree"])))
                    elif calculation["kind"] == "weighted":
                        self.assertAlmostEqual(step["idf"], math.log(
                            (calculation["triple_count"] + 1) / (calculation["relation_count"] + 1)))
                        self.assertAlmostEqual(step["weight"],
                                               step["idf"] / math.log(max(2, calculation["anchor_degree"])))
                    elif calculation["kind"] == "relation":
                        self.assertAlmostEqual(step["idf"], math.log(
                            (calculation["triple_count"] + 1) / (calculation["relation_count"] + 1)))
                        self.assertEqual(set(calculation["checks"]), candidates)
                        self.assertEqual(
                            {candidate for candidate, check in calculation["checks"].items() if check["matches"]},
                            {update["candidate"] for update in step["contributions"]},
                        )
                        self.assertTrue(all(check["matches"] or check["reason"] in ("no_neighbor", "relation", "direction")
                                            for check in calculation["checks"].values()))
                    for update in step["contributions"]:
                        candidate = update["candidate"]
                        self.assertIn(candidate, candidates)
                        before = totals.get(candidate, 0)
                        if calculation["kind"] == "jaccard":
                            union = calculation["target_degree"] + calculation["candidate_degrees"][candidate] - before
                            self.assertAlmostEqual(update["score"], before / union)
                        elif calculation["kind"] == "relation":
                            self.assertAlmostEqual(update["delta"], calculation["checks"][candidate]["matches"] * step["idf"])
                        else:
                            self.assertAlmostEqual(update["delta"], step["weight"])
                        totals[candidate] = update.get("score", before + update["delta"])
                if final["prediction"] is not None:
                    self.assertAlmostEqual(totals[final["prediction"]], final["ranking"][0]["score"])
                for candidate, score in methods[method]["scores"].items():
                    self.assertAlmostEqual(score, totals.get(candidate, 0))

import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from audit_demo.app import create_app
from audit_demo.service import AuditService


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

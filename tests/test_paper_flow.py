import hashlib
import json
import math
from pathlib import Path
import re
import tempfile
import unittest

import numpy as np

from fb15k_demo.baselines import METHODS, STRUCTURAL, structural_scores
from fb15k_demo.common import CORPORA, DEMO, PRIVATE, corpus_path, load_upstream, read_json, sha256, triples
from fb15k_demo.export import opaque
from fb15k_demo.paper_flow import build_paper_flow


def strings(value):
    if isinstance(value, dict):
        for key, item in value.items():
            yield key
            yield from strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from strings(item)
    elif isinstance(value, str):
        yield value


@unittest.skipUnless((DEMO / "cases.json").exists(), "Cần corpus FB15k-237 đã chuẩn bị")
class PaperFlowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        directory = tempfile.TemporaryDirectory()
        cls.addClassCleanup(directory.cleanup)
        cls.root = Path(directory.name)
        cls.output = cls.root / "data/demo/paper_flow"
        cls.manifest = build_paper_flow(cls.output)

    def test_six_http_traces_match_the_verified_public_artifacts(self):
        from fastapi.testclient import TestClient
        from audit_demo.app import create_app
        from audit_demo.service import AuditService

        with TestClient(create_app(AuditService(root=self.root))) as client:
            listing = client.get("/api/paper-flow/cases")
            self.assertEqual(listing.status_code, 200)
            self.assertEqual(listing.json()["cases"], self.manifest["cases"])
            for entry in listing.json()["cases"]:
                response = client.get("/api/paper-flow/trace", params={k: entry[k] for k in ("corpus", "target")})
                self.assertEqual(response.status_code, 200)
                data = response.json()
                self.assertFalse({"identified", "answers", "truth", "hit", "move_events"}.intersection(strings(data)))
                layout = data["subgraph"]["layout"]
                self.assertEqual(layout.pop("positions"), read_json(self.output / layout["file"]))
                self.assertEqual(data, read_json(self.output / entry["file"]))

    def test_generation_is_byte_reproducible(self):
        second = self.output.with_name("second")
        build_paper_flow(second)
        def hashes(root):
            return {p.relative_to(root): sha256(p) for p in root.rglob("*.json")}
        self.assertEqual(hashes(self.output), hashes(second))

    def test_overview_and_layouts_match_ui0b_and_manifest(self):
        files = [self.manifest["overview"], *self.manifest["cases"]]
        for item in files:
            path = self.output / item["file"]
            self.assertEqual(sha256(path), item["sha256"])
            data = read_json(path)
            graph = data.get("subgraph", data)
            ids = {n["id"] for n in graph["nodes"]}
            self.assertTrue(all({e["source"], e["target"]} <= ids for e in graph["edges"]))
            coordinates = self.output / graph["layout"]["file"]
            self.assertEqual(graph["layout"]["sha256"], sha256(coordinates))
            maps = read_json(coordinates)
            self.assertEqual(set(maps), {"2", "3"})
            for dimension, positions in maps.items():
                self.assertEqual(set(positions), ids)
                for position in positions.values():
                    self.assertEqual(set(position), {"x", "y", "z"})
                    self.assertTrue(all(math.isfinite(v) for v in position.values()))
                    if dimension == "2":
                        self.assertEqual(position["z"], 1)
        overview = read_json(self.output / self.manifest["overview"]["file"])
        self.assertEqual((len(overview["nodes"]), len(overview["edges"])), (1000, 4014))
        self.assertEqual(overview["layout"]["sample_sha256"],
                         "d3783ee88a2ac50178dae1bd8c13f15bedd1ee356d797be9ba73075a0c2142b0")
        self.assertEqual(overview["layout"]["sha256"],
                         "10003ea611e12b292699b85f8550bb4f69b41e0f691a34500db1261478f6d769")

    def test_every_final_matches_published_row_and_ppr_projection(self):
        selected_15 = [(c["id"], c["target"]) for c in self.manifest["cases"] if c["corpus"] == "15"]
        self.assertEqual(selected_15, [("ra_margin_1", "MASK_A1B38BBA5BAD5BC5"),
                                       ("ra_margin_2", "MASK_F0465947E6986F3F"),
                                       ("ra_tie_max", "MASK_3AD4B5C5FE350435")])
        selected = {c["target"] for c in self.manifest["cases"] if c["corpus"] == "05"}
        self.assertEqual(selected, {c["target"] for c in read_json(DEMO / "cases.json")["cases"]})
        for rate in ("05", "15"):
            self.check_published_corpus(rate)

    def check_published_corpus(self, rate):
        source = DEMO / "corpora" / rate / "attacks.jsonl"
        entries = [entry for entry in self.manifest["cases"] if entry["corpus"] == rate]
        selected = {entry["target"] for entry in entries}
        with source.open(encoding="utf-8") as handle:
            rows = {r["target"]: r["methods"] for r in map(json.loads, handle) if r["target"] in selected}
        upstream = load_upstream("paper_ppr_reference", "baselines/run_non_llm_baselines.py")
        graph = upstream.build_graph_structures(list(triples(corpus_path(rate) / "train.txt")))
        starts = {opaque("MASK", n): i for n, i in graph["node_to_id"].items() if n.startswith("/m/")}
        aliases = {}
        for (h, _, t), (ph, _, pt) in zip(triples(corpus_path(rate) / "train.txt"),
                                          triples(DEMO / "corpora" / rate / "triples.tsv"), strict=True):
            aliases[h], aliases[t] = ph, pt
        reverse = {v: k for k, v in aliases.items()}
        for entry in entries:
            trace = read_json(self.output / entry["file"])
            target = entry["target"]
            self.assertEqual(trace["schema"], "paper_flow_trace/1")
            shown = set(trace["display"]["candidates"])
            scores = structural_scores(graph, reverse[target])
            for method, values in scores.items():
                totals = dict.fromkeys(shown, 0.0)
                hidden = []
                for step in trace["methods"][method]["steps"]:
                    hidden.append(step["hidden"]["total"])
                    for update in step["contributions"]:
                        totals[update["candidate"]] += update["delta"]
                for candidate, value in totals.items():
                    self.assertAlmostEqual(value, values.get(reverse[candidate], 0), delta=1e-9)
                self.assertAlmostEqual(math.fsum(hidden),
                                       math.fsum(v for c, v in values.items() if aliases[c] not in shown),
                                       delta=1e-9)
                for row in rows[target][method]["ranking"]:
                    if row["candidate"] in shown:
                        self.assertAlmostEqual(totals[row["candidate"]], row["score"], delta=1e-9)
            self.assertEqual(trace["attacks_sha256"], sha256(source))
            self.assertEqual(set(trace["methods"]), set(METHODS))
            if entry["id"] == "ra_tie_max":
                ra = trace["methods"]["resource_allocation"]["final"]
                self.assertIsNone(ra["prediction"])
                self.assertGreater(ra["top_ties"], 1)
                self.assertGreater(ra["scored_candidates"], 0)
            for method, replay in trace["methods"].items():
                self.assertEqual(replay["final"], rows[target][method])
            frames = trace["methods"]["ppr_pagerank"]["frames"]
            self.assertEqual([f["iteration"] for f in frames], list(range(1, 16)))
            matrix = graph["P_T"]
            vector = upstream.compute_ppr_vector(matrix, starts[target], matrix.shape[0], 0.85, 15)
            ppr_order = sorted(graph["all_ind_nodes"], key=lambda c: (-float(vector[graph["node_to_id"][c]]), c))
            expected = set(scores["common_neighbors"])
            if len(expected) > 60:
                expected = set(ppr_order[:10])
                for method in set(STRUCTURAL) - {"ppr_pagerank"}:
                    positive = [(v, c) for c, v in scores[method].items() if v > 0]
                    expected.update(c for _, c in sorted(positive, key=lambda pair: (-pair[0], pair[1]))[:10])
            self.assertEqual(shown, {aliases[c] for c in expected})
            self.assertEqual(trace["display"]["ppr_candidates"], [aliases[c] for c in ppr_order[:30]])
            for n in trace["subgraph"]["nodes"]:
                neighbors = graph["neighbors"][reverse[n["id"]]]
                self.assertEqual(n["degree"], len(neighbors))
                self.assertEqual(n["person_count"], sum(aliases[c].startswith(("IND_", "MASK_", "PERS_"))
                                                        for c in neighbors))
            node_ids = {n["id"] for n in trace["subgraph"]["nodes"]}
            for frame in frames:
                self.assertEqual(set(frame["mass"]), node_ids)
                reference = upstream.compute_ppr_vector(matrix, starts[target], matrix.shape[0], 0.85,
                                                         frame["iteration"])
                for node, mass in frame["mass"].items():
                    self.assertEqual(mass, reference[graph["node_to_id"][reverse[node]]])
            for row in rows[target]["ppr_pagerank"]["ranking"]:
                self.assertEqual(frames[-1]["mass"][row["candidate"]], row["score"])
            self.assertEqual(frames[-1]["vector_sha256"],
                             hashlib.sha256(vector.astype("<f4", copy=False).tobytes()).hexdigest())
            self.assertEqual(frames[-1]["total_mass"], vector.sum(dtype=np.float64))
            self.assertEqual(frames[-1]["candidate_mass"], vector[graph["ind_indices"]].sum(dtype=np.float64))

    def test_public_artifacts_exclude_private_identifiers_and_fields(self):
        names = set(read_json(PRIVATE / "identity_map.json")["person_labels"])
        banned = {"evaluation", "truth", "answer", "answer_key", "hit", "move_events", "aliases",
                  "victims", "true_target", "real_name", "misfiled", "identity_map"}
        original_id = re.compile(r"/m/[a-z0-9_]+|(?<!\w)IND_\d{5}(?!\w)")
        for path in self.output.rglob("*.json"):
            for value in strings(read_json(path)):
                self.assertFalse(value in banned or value in names or original_id.search(value),
                                 f"Trường hoặc định danh riêng tư trong {path.name}")

    def test_evolution_matches_all_published_incident_edges(self):
        traces = [read_json(self.output / entry["file"]) for entry in self.manifest["cases"]]
        targets = {trace["target"] for trace in traces}
        for rate in CORPORA:
            path = DEMO / "corpora" / rate / "triples.tsv"
            self.assertEqual(sha256(path), self.manifest["evolution_corpus_sha256"][rate])
            expected = {target: [] for target in targets}
            for i, (h, r, t) in enumerate(triples(path)):
                for target in targets.intersection((h, t)):
                    expected[target].append((f"{rate}-e{i}", h, r, t))
            for trace in traces:
                edges = trace["evolution"][rate]
                self.assertEqual([(e["id"], e["source"], e["relation"], e["target"]) for e in edges],
                                 expected[trace["target"]])

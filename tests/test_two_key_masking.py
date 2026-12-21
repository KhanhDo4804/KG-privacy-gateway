import unittest

from audit_demo.masking import _mask_graph
from audit_demo.source_triples import build_simulated_source
from company_rag.two_key_dataset import apply_move, build_base, move_pools
from company_rag.v3_dataset import fingerprint, json_bytes


def classified(graph, classes, kind):
    return sum(classes.get(relation) == kind for _, relation, _ in graph["triples"])


class MaskingTests(unittest.TestCase):
    def test_two_key_release_matches_corpus_00_with_the_same_source(self):
        plan, source, manifest = build_simulated_source()
        base = build_base(source, plan, manifest["seed"])
        expected, _, _, _ = apply_move(base, move_pools(base), manifest["seed"], "00", plan["move"]["corpora"]["00"])
        _, graph, _, classes, built = _mask_graph("two-key")
        self.assertEqual(built["files"]["source.json"], manifest["files"]["source.json"])
        self.assertEqual(built["files"]["release/00.json"], fingerprint(json_bytes(expected)))
        self.assertEqual((classified(graph, classes, "ordinary"), classified(graph, classes, "sensitive")), (11266, 762))
        self.assertEqual({key for key, kind in classes.items() if kind == "sensitive"},
                         set(plan["release"]["sensitive_relations"]))
        self.assertEqual({key for key, kind in classes.items() if kind == "ordinary"}, base.ordinary_relations)

    def test_full_masking_keeps_the_facts_and_uses_one_masked_key_per_employee(self):
        _, graph, _, classes, manifest = _mask_graph("full")
        roles = [node["key_role"] for node in graph["nodes"]]
        self.assertEqual((roles.count("masked"), roles.count("identified")), (600, 0))
        self.assertEqual((classified(graph, classes, "ordinary"), classified(graph, classes, "sensitive")), (11266, 762))
        projects = [head for head, relation, _ in graph["triples"] if relation == "works_on_project"]
        self.assertEqual(len(projects), 705)
        for head in projects:
            self.assertRegex(head, r"^ANO_\d{5}$")
        self.assertNotIn(b"SRC_", json_bytes(graph))
        self.assertEqual(manifest["files"]["release/full.json"], _mask_graph("full")[4]["files"]["release/full.json"])


if __name__ == "__main__":
    unittest.main()

"""Gateway input files: key spaces, byte-for-byte reproducibility and the round-trip check."""
import csv
from hashlib import sha256
import io
import json
from pathlib import Path
import shutil
import tempfile
import unittest

from company_rag.two_key_dataset import destination_for
from company_rag.v3_dataset import DEFAULT_OUTPUT as V3_1_OUTPUT

from risk_engine import export_gateway as gateway


ROOT = Path(__file__).resolve().parents[1]
SEED = 4242
HAS_V3_2 = (destination_for(SEED, "standard") / "manifest.json").is_file()
HAS_V3_3 = (destination_for(SEED, "inverse") / "manifest.json").is_file()
HAS_V3_1 = (V3_1_OUTPUT / str(SEED) / "manifest.json").is_file()
NEEDS_DATA = unittest.skipUnless(HAS_V3_1 and HAS_V3_2 and HAS_V3_3,
                                 "Cần bộ dữ liệu công ty giả lập v3.1, v3.2 và v3.3 seed 4242 trên máy")
# Bundle name -> (kind, two-key version).
SETS = {"nhay_cam_v3_3": ("nhay_cam", "v3_3"), "nhay_cam_v3_2": ("nhay_cam", "v3_2"), "che_het": ("che_het", "v3_3")}
REVERSE = {"department_has_member": "belongs_to_department", "department_headed_by": "heads_department",
           "project_has_member": "works_on_project", "project_led_by": "leads_project",
           "team_has_member": "member_of_team", "team_led_by": "leads_team"}


def lines(content: bytes) -> list[str]:
    text = content.decode("utf-8")
    assert text.endswith("\n") and "\r" not in text
    return text.split("\n")[:-1]


class Relabel(unittest.TestCase):
    def test_moves_ordinary_facts_to_the_named_key_and_keeps_sensitive_ones(self):
        release = {"nodes": [], "triples": [["ANO_1", "has_skill", "SKILL_A"], ["ANO_1", "salary_band", "SALARY_1"],
                                             ["NV0001", "has_skill", "SKILL_B"], ["SKILL_A", "skill_in_group", "SG_1"]]}
        fixed = gateway.relabel(release, {"ANO_1": "NV0001"}, {"has_skill"})
        self.assertEqual(fixed["triples"], [("ANO_1", "salary_band", "SALARY_1"), ("NV0001", "has_skill", "SKILL_A"),
                                            ("NV0001", "has_skill", "SKILL_B"), ("SKILL_A", "skill_in_group", "SG_1")])

    def test_tsv_rejects_tabs_and_empty_values(self):
        with self.assertRaises(ValueError):
            gateway.tsv_bytes([("ANO_1", "has_skill", "A\tB")])
        with self.assertRaises(ValueError):
            gateway.tsv_bytes([("ANO_1", "has_skill", "")])

    def test_relation_with_two_tail_types_is_refused(self):
        types = {"ANO_1": "employee", "A": "skill", "B": "skill_group"}
        with self.assertRaises(ValueError):
            gateway.relation_table([("ANO_1", "has_skill", "A"), ("ANO_1", "has_skill", "B")], types,
                                   {"has_skill": "thuong"}, set())

    def test_reverse_relation_names_its_forward_relation(self):
        types = {"NV0001": "employee", "DEP_1": "department"}
        table = gateway.relation_table([("NV0001", "belongs_to_department", "DEP_1"),
                                        ("DEP_1", "department_has_member", "NV0001")], types,
                                       {"belongs_to_department": "thuong", "department_has_member": "thuong"}, set(),
                                       {"belongs_to_department": "department_has_member"})
        self.assertEqual(table.decode("utf-8").splitlines()[1:], [
            "belongs_to_department,thuong,khong,employee,department,",
            "department_has_member,thuong,khong,department,employee,belongs_to_department"])


@NEEDS_DATA
class Bundles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bundles = {name: gateway.bundle(SEED, kind, version=version) for name, (kind, version) in SETS.items()}
        source = json.loads((V3_1_OUTPUT / str(SEED) / "source.json").read_bytes())
        cls.names = sorted({row["full_name"] for row in source["employees"]}, key=len, reverse=True)
        cls.source_ids = {row["id"] for row in source["employees"]}

    def test_format_of_the_four_files(self):
        for kind, files in self.bundles.items():
            with self.subTest(kind=kind):
                self.assertEqual(set(files), {*gateway.FILES, gateway.MANIFEST})
                relations = list(csv.reader(io.StringIO(files["quan_he.csv"].decode("utf-8"), newline="")))
                self.assertEqual(tuple(relations[0]), gateway.HEADER)
                labels = {row[0]: row[1] for row in relations[1:]}
                self.assertTrue(set(labels.values()) <= {"thuong", "nhay_cam", "danh_muc"})
                self.assertTrue(all(row[2] in ("co", "khong") and row[3] and row[4] for row in relations[1:]))
                for name in ("ban_nhap.tsv", "kg_goc.tsv"):
                    rows = [line.split("\t") for line in lines(files[name])]
                    self.assertTrue(all(len(row) == 3 and all(row) for row in rows), name)
                    self.assertEqual(rows, sorted(rows), name)
                    self.assertEqual(len(rows), len({tuple(row) for row in rows}), name)
                    self.assertTrue({row[1] for row in rows} <= labels.keys(), name)
                mapping = [line.split("\t") for line in lines(files["anh_xa.tsv"])]
                self.assertEqual(len(mapping), 600)
                self.assertTrue(all(len(row) == 2 and row[0].startswith("ANO_") for row in mapping))
                self.assertFalse(any(row[1].startswith("NV") for row in mapping))
                self.assertEqual(len({row[0] for row in mapping}), 600)
                self.assertEqual(len({row[1] for row in mapping}), 600)
                manifest = json.loads(files[gateway.MANIFEST])
                for name in gateway.FILES:
                    self.assertEqual(manifest["files"][name]["sha256"], sha256(files[name]).hexdigest())

    def test_source_ids_and_profiles_stay_out_and_full_mask_has_no_names(self):
        for kind, files in self.bundles.items():
            for name, content in files.items():
                text = content.decode("utf-8")
                with self.subTest(kind=kind, file=name):
                    self.assertNotIn("SRC_", text)
                    self.assertNotIn("PUB_", text)
                    self.assertNotIn("@", text)
                    if (kind == "che_het" and name == "ban_nhap.tsv") or name in {"quan_he.csv", gateway.MANIFEST}:
                        self.assertFalse(any(person in text for person in self.names))

    def test_full_mask_draft_has_only_masked_people_and_sensitive_facts_stay_on_masked_keys(self):
        files = self.bundles["che_het"]
        release = json.loads((V3_1_OUTPUT / str(SEED) / "release/L2.json").read_bytes())
        self.assertEqual(files["ban_nhap.tsv"], gateway.tsv_bytes(release["triples"]))
        rows = [line.split("\t") for line in lines(files["ban_nhap.tsv"])]
        self.assertFalse([row for row in rows if row[0].startswith("NV") or row[2].startswith("NV")])
        sensitive = {"has_disability_status", "has_medical_condition", "receives_treatment", "salary_band"}
        for name in ("nhay_cam_v3_3", "nhay_cam_v3_2"):
            two_key = [line.split("\t") for line in lines(self.bundles[name]["ban_nhap.tsv"])]
            self.assertTrue(all(row[0].startswith("ANO_") for row in two_key if row[1] in sensitive), name)

    def test_full_mask_private_files_use_the_original_named_keys(self):
        files = self.bundles["che_het"]
        self.assertEqual(files["anh_xa.tsv"], self.bundles["nhay_cam_v3_3"]["anh_xa.tsv"])
        named = {line.split("\t")[1] for line in lines(files["anh_xa.tsv"])}
        relations = gateway.parse_relations(files["quan_he.csv"])
        original_people = set()
        for line in lines(files["kg_goc.tsv"]):
            head, relation, tail = line.split("\t")
            if relations[relation]["kieu_dau"] == gateway.PERSON:
                original_people.add(head)
            if relations[relation]["kieu_duoi"] == gateway.PERSON:
                original_people.add(tail)
        self.assertEqual(original_people, named)
        self.assertEqual(len(named), 600)

    def test_only_v3_3_has_reverse_relations_and_each_names_its_forward_relation(self):
        def forward(name):
            rows = list(csv.reader(io.StringIO(self.bundles[name]["quan_he.csv"].decode("utf-8"), newline="")))[1:]
            return {row[0]: row[5] for row in rows if row[5]}
        self.assertEqual(forward("nhay_cam_v3_3"), REVERSE)
        self.assertEqual(forward("nhay_cam_v3_2"), {})
        self.assertEqual(forward("che_het"), {})

    def test_two_key_files_keep_the_exact_original_named_keys(self):
        for name in ("nhay_cam_v3_3", "nhay_cam_v3_2"):
            with self.subTest(bundle=name):
                files = self.bundles[name]
                _, _, base = gateway._two_key(SEED, SETS[name][1])
                mapping = {row["masked_key"]: row["identified_key"] for row in base.identities}
                self.assertEqual(dict(line.split("\t") for line in lines(files["anh_xa.tsv"])), mapping)
                self.assertEqual(files["kg_goc.tsv"], gateway.tsv_bytes(
                    (mapping.get(head, head), relation, mapping.get(tail, tail)) for head, relation, tail in base.triples))
        self.assertEqual(self.bundles["nhay_cam_v3_3"]["anh_xa.tsv"], self.bundles["nhay_cam_v3_2"]["anh_xa.tsv"])
        self.assertEqual(gateway.folder_for(SEED, "nhay_cam").name, "nhay_cam_v3_3")
        self.assertEqual(gateway.folder_for(SEED, "nhay_cam", version="v3_2").name, "nhay_cam")

    def test_employee_codes_follow_the_named_key_order(self):
        source = json.loads((V3_1_OUTPUT / str(SEED) / "source.json").read_bytes())
        codes = gateway.employee_codes(source, SEED)
        self.assertEqual(set(codes), self.source_ids)
        self.assertEqual(sorted(codes.values()), [f"NV{index:04d}" for index in range(1, 601)])

    def test_same_bytes_when_built_again(self):
        for name, (kind, version) in SETS.items():
            with self.subTest(bundle=name):
                self.assertEqual(gateway.bundle(SEED, kind, version=version), self.bundles[name])

    def test_export_writes_the_bundle_and_a_second_export_changes_nothing(self):
        with tempfile.TemporaryDirectory() as folder:
            first = gateway.export(SEED, "che_het", out=Path(folder))
            second = gateway.export(SEED, "che_het", out=Path(folder))
            self.assertFalse(first["unchanged"])
            self.assertTrue(second["unchanged"])
            written = Path(folder) / str(SEED) / "che_het"
            self.assertEqual({path.name: path.read_bytes() for path in written.iterdir()}, self.bundles["che_het"])

    def test_export_refuses_public_data_folder(self):
        with self.assertRaises(ValueError):
            gateway.export(SEED, "che_het", out=ROOT / "data" / "public" / "gateway_demo")


@NEEDS_DATA
class ReadBack(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.folder)
        self.path = Path(gateway.export(SEED, "nhay_cam", out=self.folder)["folder"])

    def rewrite(self, name, transform):
        content = transform((self.path / name).read_bytes())
        (self.path / name).write_bytes(content)
        manifest = json.loads((self.path / gateway.MANIFEST).read_bytes())
        manifest["files"][name]["sha256"] = sha256(content).hexdigest()
        (self.path / gateway.MANIFEST).write_bytes(json.dumps(manifest).encode("utf-8"))

    def test_reverse_relation_with_unknown_forward_relation_is_refused(self):
        self.rewrite("quan_he.csv", lambda content: content.replace(b",belongs_to_department\n", b",works_at_branch\n"))
        with self.assertRaisesRegex(ValueError, "chiều xuôi"):
            gateway.read_inputs(self.path)

    def test_changed_file_without_new_manifest_is_refused(self):
        (self.path / "ban_nhap.tsv").write_bytes((self.path / "ban_nhap.tsv").read_bytes() + b"ANO_00001\thas_skill\tX\n")
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            gateway.read_inputs(self.path)

    def test_unknown_relation_is_refused(self):
        self.rewrite("ban_nhap.tsv", lambda content: content + b"ANO_00001\tlikes\tX\n")
        with self.assertRaisesRegex(ValueError, "likes"):
            gateway.read_inputs(self.path)

    def test_masked_key_missing_from_mapping_is_refused(self):
        self.rewrite("ban_nhap.tsv", lambda content: content + b"ANO_99999\thas_skill\tSKILL_X\n")
        with self.assertRaisesRegex(ValueError, "ANO_99999"):
            gateway.read_inputs(self.path)

    def test_row_with_two_columns_is_refused(self):
        self.rewrite("kg_goc.tsv", lambda content: content + b"NV0001\thas_skill\n")
        with self.assertRaisesRegex(ValueError, "3 cột"):
            gateway.read_inputs(self.path)

    def test_mapping_row_with_a_name_column_is_refused(self):
        self.rewrite("anh_xa.tsv", lambda content: content.replace(b"\n", b"\tTen\n", 1))
        with self.assertRaisesRegex(ValueError, "anh_xa"):
            gateway.read_inputs(self.path)


@NEEDS_DATA
class RoundTrip(unittest.TestCase):
    """Score the files read back and compare with the stored M3 results and Fix ladder (seed 4242)."""

    @classmethod
    def setUpClass(cls):
        cls.folder = Path(tempfile.mkdtemp())
        cls.results = {name: gateway.check(Path(gateway.export(SEED, kind, out=cls.folder, version=version)["folder"]))
                       for name, (kind, version) in SETS.items()}

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.folder)

    def test_two_key_drafts_and_fix_match_stored_results(self):
        for name, violations, hits in (("nhay_cam_v3_3", 448, 61), ("nhay_cam_v3_2", 54, 8)):
            with self.subTest(bundle=name):
                result = self.results[name]
                self.assertEqual(result["matches"], {"before": True, "fix": True, "release": True, "fix_equals_00": True})
                self.assertFalse(result["before"]["passed"])
                self.assertEqual((result["before"]["violations"], result["before"]["hits"]), (violations, hits))
                self.assertTrue(result["fix"]["passed"])
                self.assertEqual((result["fix"]["violations"], result["fix"]["schema_flags"]), (0, 0))
                self.assertEqual(result["before"]["controls"], {"random_global": 2, "random_2hop": 3 if name.endswith("3_3") else 0})
                self.assertEqual(result["fix"]["controls"], {"random_global": 2, "random_2hop": 0})

    def test_full_mask_ladder_matches_stored_report_and_percent_gate(self):
        result = self.results["che_het"]
        self.assertEqual(result["matches"], {"cells": True, "steps": True, "percent_gate": True})
        self.assertEqual((result["stop"], result["result"]), ("generalize", "pass"))
        self.assertEqual(result["cells"]["original"]["mid"]["hits"], 196)
        self.assertEqual(result["cells"]["generalize"]["mid"]["hits"], 25)
        stored = json.loads((gateway.REPORTS / f"full_mask_ladder_{SEED}.json").read_bytes())
        for step, exposures in result["cells"].items():
            for exposure, scores in exposures.items():
                methods = stored["cells"][step][exposure]["methods"]
                self.assertEqual(scores["controls"], {key: methods[key]["hits"] for key in ("random_global", "random_2hop")})

    def test_full_mask_legacy_nv_keys_still_match_the_named_inputs(self):
        files = gateway.bundle(SEED, "che_het")
        side = gateway.admin_side(SEED)
        codes = {name: code for code, name in side["employee_names"].items()}
        masked_to_name = dict(line.split("\t") for line in lines(files["anh_xa.tsv"]))
        legacy = {**files, "anh_xa.tsv": gateway.tsv_bytes((key, codes[name]) for key, name in masked_to_name.items())}
        legacy["kg_goc.tsv"] = gateway.tsv_bytes((codes.get(head, head), relation, codes.get(tail, tail))
                                                 for head, relation, tail in gateway._triples(files["kg_goc.tsv"], "kg_goc.tsv"))
        inputs = gateway.parse_inputs(legacy, "che_het", seed=SEED, corpus=gateway.LEVEL)
        score = gateway.cell(gateway.full_mask_evaluator(inputs, side)(inputs.release, "mid", f"{gateway.LEVEL}:ladder:original"))
        stored = json.loads((gateway.REPORTS / f"full_mask_ladder_{SEED}.json").read_bytes())
        self.assertEqual(gateway._plain(score), stored["cells"]["original"]["mid"])

    def test_timings_are_recorded(self):
        self.assertTrue({"doc_4_file", "kiem_dinh", "fix"} <= self.results["nhay_cam_v3_3"]["seconds"].keys())
        self.assertTrue({"doc_4_file", "kiem_dinh", "fix_buoc_1", "fix_buoc_2"} <= self.results["che_het"]["seconds"].keys())


if __name__ == "__main__":
    unittest.main()

"""Export the four Gateway input files from the simulated company data, and check them by scoring them again.

The Gateway reads four files (docs/GATEWAY_APP.md, mục 4):

- `ban_nhap.tsv`  the draft the company means to send: `đầu<TAB>quan_hệ<TAB>đuôi`;
- `kg_goc.tsv`    the KG before masking, with the catalogue relations;
- `anh_xa.tsv`    `ANO_xxxxx<TAB>named key`, kept inside the trusted zone;
- `quan_he.csv`   `quan_he,loai,nguoi_ngoai_biet,kieu_dau,kieu_duoi,chieu_xuoi` (loai: thuong / nhay_cam /
                  danh_muc; chieu_xuoi: for a reverse-direction relation, its forward relation, else empty).

Two kinds of draft:

- `nhay_cam`: the two-key release of one corpus (default 15, the draft with labelling errors), v3.3 (organisational
  relations in both directions, the main demo set) or v3.2 (one direction, kept as reference);
- `che_het`:  the L2 release of v3.1 that `deal.py` and the Fix ladder score (every employee is only `ANO_`).

The original KG and mapping use the corpus named key, including any suffix that distinguishes duplicate names.
The `nhay_cam` draft retains its named nodes. The `che_het` draft identifies employees only by their `ANO_` keys.
Employee codes `NV0001…` are used for admin display and supported for previously uploaded files.

The files hold the mapping table and the original KG, so they stay in the trusted zone:
`data/private/gateway_demo/<seed>/<folder>/` (`nhay_cam_v3_3`, `nhay_cam` for v3.2, `che_het`), with `manifest.json` (SHA-256 of each file). The public KG and its
identity table stay with the admin and are never written here.

    python -m risk_engine.export_gateway --seed 4242 --kind nhay_cam --kind che_het --check
    python -m risk_engine.export_gateway --seed 4242 --kind nhay_cam --two-key v3_2 --check
"""
from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass
from hashlib import sha256
import io
import json
from pathlib import Path
import re
import time

from company_rag.two_key_dataset import (
    INVERSE, PLAN as PLAN_V3_2, STANDARD, BaseRelease, build_base, destination_for, identity_keys, plan_path,
    read_dataset,
)
from company_rag.v3_dataset import (
    DEFAULT_OUTPUT as V3_1_OUTPUT, REGULAR_RELATIONS, ROOT, SENSITIVE_RELATIONS, json_bytes, load_dataset,
)
from company_rag.v3_graphs import identity_rows
from fb15k_demo.baselines import STRUCTURAL

from .deal import ATTACK_EXPOSURES, LEVEL, MAIN_EXPOSURE, Evaluator, source_facts
from .full_mask_auditoring import generalize
from .full_mask_ladder import (
    PERCENT_GATE, PERCENT_THRESHOLD, REPORTS, STEPS, cell, digest, drop_rare_values, ordinary_edges, regate, stop_step,
)
from .two_key_mitigation import Case

VERSION = 1
KINDS = ("nhay_cam", "che_het")
FILES = ("ban_nhap.tsv", "kg_goc.tsv", "anh_xa.tsv", "quan_he.csv")
MANIFEST = "manifest.json"
OUTPUT = ROOT / "data" / "private" / "gateway_demo"
PUBLIC_DATA = ROOT / "data" / "public"
DEFAULT_CORPUS = "15"
CODE = "NV{:04d}"
MASKED_PREFIX = "ANO_"
ORDINARY, SENSITIVE, CATALOG = "thuong", "nhay_cam", "danh_muc"
HEADER = ("quan_he", "loai", "nguoi_ngoai_biet", "kieu_dau", "kieu_duoi", "chieu_xuoi")
# Two-key versions: name -> dataset variant, output folder and the M3 report suffix.
TWO_KEY = {"v3_3": (INVERSE, "nhay_cam_v3_3", "_inverse"), "v3_2": (STANDARD, "nhay_cam", "")}
DEFAULT_TWO_KEY = "v3_3"
KNOWN = {True: "co", False: "khong"}
PERSON = "employee"


# Export --------------------------------------------------------------------------------------------------------

def _employee_directory(source: dict, seed: int) -> dict[str, tuple[str, str]]:
    """Employee id -> (named key, NV code), including any duplicate-name suffix."""
    rows, _ = identity_keys(source, seed, json.loads(PLAN_V3_2.read_bytes())["release"])
    ordered = sorted(rows, key=lambda row: row["identified_key"])
    return {row["employee_id"]: (row["identified_key"], CODE.format(index)) for index, row in enumerate(ordered, 1)}


def employee_codes(source: dict, seed: int) -> dict[str, str]:
    """Employee id -> `NVxxxx`, numbered in the order of the two-key named key."""
    return {employee: code for employee, (_, code) in _employee_directory(source, seed).items()}


def tsv_bytes(rows) -> bytes:
    rows = sorted(set(map(tuple, rows)))
    if any(any(char in value for value in row for char in "\t\r\n") or not all(row) for row in rows):
        raise ValueError("Giá trị trong file TSV chứa tab, xuống dòng hoặc rỗng.")
    return "".join("\t".join(row) + "\n" for row in rows).encode("utf-8")


def public_relations(public: dict) -> set[str]:
    """Relations an outsider can know: those the admin's public KG attaches to a `PUB_` profile."""
    return {relation for head, relation, tail in public["triples"]
            if head.startswith("PUB_") or tail.startswith("PUB_")}


def relation_table(triples, types: dict[str, str], labels: dict[str, str], known: set[str],
                   inverses: dict[str, str] | None = None) -> bytes:
    """One row per relation: label, whether outsiders can know it, the one head and tail type it joins, and for a
    reverse-direction relation the forward relation it mirrors (facts are counted in the forward direction)."""
    forward = {reverse: relation for relation, reverse in (inverses or {}).items()}
    ends: dict[str, tuple[set, set]] = {}
    for head, relation, tail in triples:
        heads, tails = ends.setdefault(relation, (set(), set()))
        heads.add(types[head])
        tails.add(types[tail])
    missing = ends.keys() - labels.keys()
    if missing:
        raise ValueError(f"Quan hệ chưa có loại: {sorted(missing)}")
    out = io.StringIO(newline="")
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(HEADER)
    for relation in sorted(ends):
        heads, tails = ends[relation]
        if len(heads) != 1 or len(tails) != 1:
            raise ValueError(f"Quan hệ {relation} nối nhiều kiểu node.")
        writer.writerow((relation, labels[relation], KNOWN[relation in known], *heads, *tails, forward.get(relation, "")))
    return out.getvalue().encode("utf-8")


def _labels(ordinary, sensitive, catalog) -> dict[str, str]:
    labels = {}
    for relations, label in ((catalog, CATALOG), (sensitive, SENSITIVE), (ordinary, ORDINARY)):
        for relation in relations:
            if labels.setdefault(relation, label) != label:
                raise ValueError(f"Quan hệ {relation} thuộc hai loại.")
    return labels


def _check_release_keys(triples) -> None:
    """Check that a generated draft uses only the release keys, not internal or public profile codes."""
    for head, _, tail in triples:
        for node in (head, tail):
            if node.startswith(("SRC_", "PUB_", "EMP_", "IND_")) or "@" in node:
                raise ValueError("Bản nháp chứa mã nguồn, hồ sơ công khai hoặc email.")
            if node.startswith("NV"):
                raise ValueError("Bản nháp sinh ra chứa mã nhân viên NV.")


def bundle_che_het(seed: int, corpus: str | None = None) -> tuple[dict[str, bytes], dict]:
    if corpus not in (None, LEVEL):
        raise ValueError("Bản che hết chỉ có bản L2.")
    manifest, data = load_dataset(V3_1_OUTPUT / str(seed))
    if manifest["seed"] != seed:
        raise ValueError("Seed không khớp manifest.")
    source = data["source.json"]
    names = {employee: name for employee, (name, _) in _employee_directory(source, seed).items()}
    release = data[f"release/{LEVEL}.json"]
    _check_release_keys(release["triples"])
    ordinary, sensitive = source_facts(source)
    hierarchy = {tuple(row) for row in source["hierarchy_triples"]}
    original = {(names.get(head, head), relation, names.get(tail, tail)) for head, relation, tail in ordinary | sensitive}
    original |= hierarchy
    types = {row["id"]: row["type"] for row in source["entities"]}
    types.update({node["id"]: node["type"] for node in release["nodes"]})
    types.update({name: PERSON for name in names.values()})
    labels = _labels(REGULAR_RELATIONS, SENSITIVE_RELATIONS, {relation for _, relation, _ in hierarchy})
    mapping = [(row["masked_key"], names[row["employee_id"]]) for row in identity_rows(source, seed)]
    files = {
        "ban_nhap.tsv": tsv_bytes(release["triples"]),
        "kg_goc.tsv": tsv_bytes(original),
        "anh_xa.tsv": tsv_bytes(mapping),
        "quan_he.csv": relation_table(set(map(tuple, release["triples"])) | original, types, labels,
                                      public_relations(data["public_web/high.json"])),
    }
    origin = {"dataset": "Công ty giả lập v3.1", "release": f"release/{LEVEL}.json",
              "release_sha256": manifest["files"][f"release/{LEVEL}.json"]["sha256"],
              "plan_sha256": manifest["plan_sha256"]}
    return files, origin


def _two_key(seed: int, version: str = DEFAULT_TWO_KEY):
    variant = TWO_KEY[version][0]
    manifest, raw = read_dataset(destination_for(seed, variant))
    data = {name: json.loads(value) for name, value in raw.items() if name.endswith(".json")}
    base = build_base(data["source.json"], data["plan.json"], seed)
    if bool(base.inverses) != (variant == INVERSE):
        raise ValueError("Quan hệ chiều ngược không khớp phiên bản hai khóa.")
    return manifest, data, base


def two_key_releases(seed: int, corpora, version: str = DEFAULT_TWO_KEY) -> dict[str, dict]:
    """Stored two-key releases in their original key space (trusted zone, for the round-trip check)."""
    _, data, _ = _two_key(seed, version)
    return {corpus: data[f"release/{corpus}.json"] for corpus in corpora}


def bundle_nhay_cam(seed: int, corpus: str | None = None, version: str = DEFAULT_TWO_KEY) -> tuple[dict[str, bytes], dict]:
    corpus = corpus or DEFAULT_CORPUS
    manifest, data, base = _two_key(seed, version)
    if corpus not in manifest["corpora"]:
        raise ValueError(f"Corpus {corpus} không có trong bộ hai khóa {version}.")
    source, plan = data["source.json"], data["plan.json"]
    mapping = {row["masked_key"]: row["identified_key"] for row in base.identities}
    release = data[f"release/{corpus}.json"]["triples"]
    _check_release_keys(release)
    original = {(mapping.get(head, head), relation, mapping.get(tail, tail)) for head, relation, tail in base.triples}
    types = {node["id"]: node["type"] for node in base.nodes}
    hierarchy = {relation for _, relation, _ in source["hierarchy_triples"]}
    labels = _labels(base.ordinary_relations, plan["release"]["sensitive_relations"], hierarchy)
    files = {
        "ban_nhap.tsv": tsv_bytes(release),
        "kg_goc.tsv": tsv_bytes(original),
        "anh_xa.tsv": tsv_bytes(mapping.items()),
        "quan_he.csv": relation_table(set(map(tuple, release)) | original, types, labels,
                                      public_relations(data["public_web/high.json"]), base.inverses),
    }
    origin = {"dataset": f"Công ty giả lập {version.replace('_', '.')}", "two_key": version, "release": f"release/{corpus}.json",
              "release_sha256": manifest["files"][f"release/{corpus}.json"]["sha256"],
              "plan_sha256": manifest["plan_sha256"]}
    return files, origin


BUNDLES = {"nhay_cam": bundle_nhay_cam, "che_het": bundle_che_het}


def bundle(seed: int, kind: str, corpus: str | None = None, version: str = DEFAULT_TWO_KEY) -> dict[str, bytes]:
    """The four files and their manifest, as bytes. Same inputs give the same bytes."""
    if kind not in BUNDLES:
        raise ValueError(f"Loại dữ liệu phải là một trong {KINDS}.")
    files, origin = bundle_nhay_cam(seed, corpus, version) if kind == "nhay_cam" else bundle_che_het(seed, corpus)
    manifest = {
        "version": VERSION, "kind": kind, "seed": seed, "origin": origin,
        "named_key": "Khóa tên nguyên gốc của corpus hai khóa, gồm hậu tố nếu có người trùng tên.",
        "files": {name: {"sha256": sha256(content).hexdigest(), "bytes": len(content),
                         "lines": content.count(b"\n")} for name, content in files.items()},
    }
    return {**files, MANIFEST: json_bytes(manifest)}


def folder_for(seed: int, kind: str, out: Path | None = None, version: str = DEFAULT_TWO_KEY) -> Path:
    return (out or OUTPUT) / str(seed) / (TWO_KEY[version][1] if kind == "nhay_cam" else kind)


def export(seed: int, kind: str, corpus: str | None = None, out: Path | None = None,
           version: str = DEFAULT_TWO_KEY) -> dict:
    """Write the bundle. Refuses `data/public/`: the mapping table and original KG stay in the trusted zone."""
    folder = folder_for(seed, kind, out, version)
    if folder.resolve().is_relative_to(PUBLIC_DATA.resolve()):
        raise ValueError("Bộ file Gateway chứa bảng ánh xạ, không được ghi vào data/public/.")
    content = bundle(seed, kind, corpus, version)
    unchanged = all((folder / name).is_file() and (folder / name).read_bytes() == value for name, value in content.items())
    folder.mkdir(parents=True, exist_ok=True)
    for name, value in content.items():
        (folder / name).write_bytes(value)
    return {"seed": seed, "kind": kind, "folder": str(folder), "unchanged": unchanged,
            "files": {name: len(value) for name, value in content.items()}}


# Read back -----------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class GatewayInputs:
    kind: str
    seed: int
    corpus: str
    release: dict
    original: set
    mapping: dict
    relations: dict
    two_key: str | None = None

    @property
    def inverses(self) -> dict[str, str]:
        """Forward relation -> its reverse-direction relation, from `chieu_xuoi`."""
        return {row["chieu_xuoi"]: name for name, row in self.relations.items() if row["chieu_xuoi"]}


def _lines(content: bytes, name: str) -> list[str]:
    """Lines of a TSV file; a final newline is optional and Windows line ends are accepted."""
    lines = _text(content, name).replace("\r\n", "\n").split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    return lines


def _triples(content: bytes, name: str) -> list[tuple]:
    rows = []
    for number, line in enumerate(_lines(content, name), 1):
        parts = line.split("\t")
        if len(parts) != 3 or not all(parts):
            raise ValueError(f"{name} dòng {number}: cần đúng 3 cột đầu, quan hệ, đuôi.")
        rows.append(tuple(parts))
    return rows


def _text(content: bytes, name: str) -> str:
    try:
        return content.decode("utf-8")
    except UnicodeDecodeError as error:
        raise ValueError(f"{name} không phải văn bản UTF-8.") from error


def parse_relations(content: bytes) -> dict[str, dict]:
    """Rows of `quan_he.csv` by relation, checked: header, labels, and each reverse relation's forward relation."""
    table = list(csv.reader(io.StringIO(_text(content, "quan_he.csv"), newline="")))
    if not table or tuple(table[0]) != HEADER:
        raise ValueError(f"quan_he.csv phải có dòng tiêu đề {','.join(HEADER)}.")
    relations = {}
    for number, row in enumerate(table[1:], 2):
        if len(row) != len(HEADER) or not row[0] or row[1] not in (ORDINARY, SENSITIVE, CATALOG) \
                or row[2] not in KNOWN.values() or not row[3] or not row[4] or row[0] in relations:
            raise ValueError(f"quan_he.csv dòng {number} sai định dạng.")
        relations[row[0]] = dict(zip(HEADER, row))
    for name, row in relations.items():
        forward = relations.get(row["chieu_xuoi"]) if row["chieu_xuoi"] else None
        if row["chieu_xuoi"] and (forward is None or forward["chieu_xuoi"] or forward["loai"] != row["loai"]
                                  or (forward["kieu_dau"], forward["kieu_duoi"]) != (row["kieu_duoi"], row["kieu_dau"])):
            raise ValueError(f"quan_he.csv: chiều xuôi của {name} không hợp lệ.")
    return relations


def relations_csv(rows) -> bytes:
    """Same layout as the exporter: header, one row per relation, `\\n` line ends."""
    lines = [",".join(HEADER)] + [",".join(row[column] for column in HEADER) for row in rows]
    return ("\n".join(lines) + "\n").encode("utf-8")


def merge_relations(*tables: bytes) -> tuple[bytes, list[str]]:
    """One relation table from several: each relation once, sorted by name. Where tables disagree on a relation the
    first table wins; the second value is the names that disagreed. The result is checked like any `quan_he.csv`."""
    rows: dict[str, dict] = {}
    conflicts = []
    for content in tables:
        for name, row in parse_relations(content.replace(b"\r\n", b"\n")).items():
            if name in rows and rows[name] != row:
                conflicts.append(name)
            rows.setdefault(name, row)
    content = relations_csv(rows[name] for name in sorted(rows))
    parse_relations(content)
    return content, sorted(set(conflicts))


def parse_mapping(content: bytes) -> dict[str, str]:
    mapping = {}
    for number, line in enumerate(_lines(content, "anh_xa.tsv"), 1):
        parts = line.split("\t")
        if len(parts) != 2 or not re.fullmatch(r"ANO_[0-9]+", parts[0]) or parts[0] in mapping:
            raise ValueError(f"anh_xa.tsv dòng {number} sai định dạng: cần đúng 2 cột ANO_xxxxx và khóa tên.")
        masked, named_key = parts
        if not named_key.strip() or "@" in named_key or named_key.startswith(("ANO_", "SRC_", "PUB_", "EMP_", "IND_")):
            raise ValueError(f"anh_xa.tsv dòng {number} có khóa tên không hợp lệ.")
        mapping[masked] = named_key
    if not mapping:
        raise ValueError("anh_xa.tsv trống.")
    if len(set(mapping.values())) != len(mapping):
        raise ValueError("anh_xa.tsv có khóa tên trùng.")
    return mapping


def check_node_type(types: dict, key: str, node_type: str, relation: str, source: str) -> None:
    previous = types.setdefault(key, node_type)
    if previous != node_type:
        raise ValueError(f"Một node trong {source} có hai kiểu ({previous} và {node_type}); "
                         f"kiểm tra quan hệ {relation} trong quan_he.csv.")


def parse_inputs(files: dict[str, bytes], kind: str, *, seed: int, corpus: str,
                 two_key: str | None = None, person_type: str = PERSON, redact_private: bool = False) -> GatewayInputs:
    """Check the four files and rebuild the draft graph with typed nodes. Errors are ValueError in Vietnamese."""
    if kind not in KINDS:
        raise ValueError(f"Loại dữ liệu phải là một trong {KINDS}.")
    missing = [name for name in FILES if name not in files]
    if missing:
        raise ValueError(f"Thiếu file: {', '.join(missing)}.")
    relations = parse_relations(files["quan_he.csv"])
    draft = _triples(files["ban_nhap.tsv"], "ban_nhap.tsv")
    original = set(_triples(files["kg_goc.tsv"], "kg_goc.tsv"))
    if not draft or not original:
        raise ValueError("ban_nhap.tsv hoặc kg_goc.tsv trống.")
    unknown = sorted({relation for _, relation, _ in original} - relations.keys())
    if unknown:
        suffix = f": {', '.join(unknown[:5])}" if all(re.fullmatch(r"[a-z0-9_]+", relation) for relation in unknown[:5]) else ""
        raise ValueError(f"kg_goc.tsv có quan hệ không có trong quan_he.csv{suffix}.")
    mapping = parse_mapping(files["anh_xa.tsv"])
    release = parse_release(draft, mapping, relations, kind, person_type, redact_private)
    return GatewayInputs(kind, seed, corpus, release, original, mapping, relations,
                         (two_key or DEFAULT_TWO_KEY) if kind == "nhay_cam" else None)


def parse_release(draft: list[tuple], mapping: dict[str, str] | None, relations: dict[str, dict], kind: str,
                  person_type: str = PERSON, redact_private: bool = True, *,
                  generalized_tails: dict[tuple[str, str], str] | None = None) -> dict:
    """Validate and type the draft independently of the original graph."""
    if not draft:
        raise ValueError("ban_nhap.tsv trống.")
    if mapping is None:
        if kind != "che_het":
            raise ValueError("Thiếu bảng ánh xạ cho bản chỉ che nhạy cảm.")
        masked = {key for head, _, tail in draft for key in (head, tail) if re.fullmatch(r"ANO_[0-9]+", key)}
        people = set()
    else:
        masked, people = set(mapping), set(mapping.values())
    nodes = {key: {"id": key, "label": key, "type": PERSON, "key_role": "masked"} for key in masked}
    if kind == "nhay_cam":
        nodes.update({key: {"id": key, "label": key, "type": PERSON, "key_role": "identified"} for key in people})
    types = dict.fromkeys(nodes, PERSON)
    named = 0
    for number, (head, relation, tail) in enumerate(draft, 1):
        if relation not in relations:
            subject = f"Quan hệ {relation}" if re.fullmatch(r"[a-z0-9_]+", relation) else "Có quan hệ"
            raise ValueError(f"{subject} trong bản nháp không có trong quan_he.csv.")
        tail_type = relations[relation]["kieu_duoi"]
        if generalized_tails:
            tail_type = generalized_tails.get((relation, tail), tail_type)
        for key, node_type in ((head, relations[relation]["kieu_dau"]), (tail, tail_type)):
            if node_type == person_type:
                node_type = PERSON
            if kind == "che_het" and (key in people or (node_type == PERSON and key not in masked)):
                raise ValueError("File không khớp loại dữ liệu: bản che hết chỉ dùng mã ANO_ cho nhân viên "
                                 f"(dòng {number}, quan hệ {relation}).")
            if key.startswith(MASKED_PREFIX) and key not in masked:
                if not re.fullmatch(r"ANO_[0-9]+", key):
                    raise ValueError("Bản nháp có mã ẩn danh sai định dạng.")
                shown = f"Mã ẩn danh ở dòng {number}" if redact_private else key
                raise ValueError(f"{shown} trong bản nháp không có trong anh_xa.tsv.")
            role = "masked" if key in masked else "identified" if key in people else "value"
            if role == "identified":
                named += 1
            check_node_type(types, key, node_type, relation, "bản nháp")
            nodes.setdefault(key, {"id": key, "label": key, "type": node_type, "key_role": role})
    if kind == "nhay_cam" and not named:
        raise ValueError("File không khớp loại dữ liệu: bản chỉ che nhạy cảm phải có khóa tên.")
    return {"nodes": [nodes[key] for key in sorted(nodes)], "triples": sorted(draft)}


def read_inputs(folder: Path) -> GatewayInputs:
    """Read an exported bundle: check each file against the manifest, then parse it."""
    manifest = json.loads((folder / MANIFEST).read_bytes())
    files = {}
    for name in FILES:
        files[name] = (folder / name).read_bytes()
        if sha256(files[name]).hexdigest() != manifest["files"][name]["sha256"]:
            raise ValueError(f"SHA-256 của {name} không khớp manifest.")
    corpus = manifest["origin"]["release"].removeprefix("release/").removesuffix(".json")
    return parse_inputs(files, manifest["kind"], seed=manifest["seed"], corpus=corpus,
                        two_key=manifest["origin"].get("two_key"))


def _of(inputs: GatewayInputs, label: str) -> set[str]:
    return {name for name, row in inputs.relations.items() if row["loai"] == label}


# Round trip ----------------------------------------------------------------------------------------------------

def _plain(value):
    return json.loads(json_bytes(value))


class Clock:
    def __init__(self):
        self.seconds: dict[str, float] = {}

    def __call__(self, name, work, *args):
        start = time.perf_counter()
        result = work(*args)
        self.seconds[name] = round(self.seconds.get(name, 0.0) + time.perf_counter() - start, 3)
        return result


def relabel(release: dict, mapping: dict[str, str], ordinary: set[str]) -> dict:
    """Gateway Fix for the two-key draft: put every ordinary fact on an `ANO_` key back on the employee's named key.

    Solution A of M3 without the MOVE log: the schema check (ordinary relation on `ANO_`) finds the edges and the
    mapping file gives the named key."""
    def swap(key, relation):
        return mapping.get(key, key) if relation in ordinary else key
    triples = {(swap(head, relation), relation, swap(tail, relation)) for head, relation, tail in release["triples"]}
    return {"nodes": release["nodes"], "triples": sorted(triples)}


def check_nhay_cam(inputs: GatewayInputs, *, reference: Path | None = None) -> dict:
    """Score the draft and its Fix from the four files, and compare with the stored M3 results (release only)."""
    clock = Clock()
    variant, _, suffix = TWO_KEY[inputs.two_key]
    plan = json.loads(plan_path(variant).read_bytes())
    ordinary = _of(inputs, ORDINARY)
    sensitive = _of(inputs, SENSITIVE)
    masked_of = {code: key for key, code in inputs.mapping.items()}
    identities = [{"employee_id": code, "identified_key": code, "masked_key": key}
                  for key, code in sorted(inputs.mapping.items())]
    triples = sorted({(masked_of[head] if relation in sensitive else head, relation, tail)
                      for head, relation, tail in inputs.original})
    base = BaseRelease([], triples, identities, {}, ordinary, inputs.inverses)
    case = Case({"seed": inputs.seed}, {}, plan, base, inputs.corpus, inputs.release, [])
    before = clock("kiem_dinh", case.evaluate, inputs.release, "none")
    fixed = clock("fix", relabel, inputs.release, inputs.mapping, ordinary)
    after = clock("fix", case.evaluate, fixed, "none")
    stored = json.loads(((reference or REPORTS) / f"two_key_m3_{inputs.seed}{suffix}.json").read_bytes())["corpora"][inputs.corpus]
    match = {"before": _plain(before) == stored["scopes"]["none"]["before"],
             "fix": _plain(after) == stored["proposals"]["A"]["after"]["none"]}
    # Compare in the original key space so score ties and random candidate order are preserved.
    sources = two_key_releases(inputs.seed, (inputs.corpus, "00"), inputs.two_key)
    match["release"] = digest(inputs.release) == digest(sources[inputs.corpus])
    match["fix_equals_00"] = digest(fixed) == digest(sources["00"])

    def view(cell):
        strongest = max(STRUCTURAL, key=lambda name: (cell["methods"][name]["hits"], -STRUCTURAL.index(name)))
        checks = {key: value for key, value in cell["gate"]["checks"].items() if key != "approval"}
        return {"violations": cell["violations"], "schema_flags": cell["gate"]["schema_flags"],
                "retained_ordinary_fraction": cell["utility"]["retained_ordinary_fraction"],
                "median_relative_error": cell["utility"]["median_relative_error"],
                "strongest": strongest, "hits": cell["methods"][strongest]["hits"], "subjects": cell["subjects"],
                "controls": {name: cell["methods"][name]["hits"] for name in ("random_global", "random_2hop")},
                "checks": checks, "passed": all(checks.values())}

    return {"kind": inputs.kind, "two_key": inputs.two_key, "seed": inputs.seed, "corpus": inputs.corpus, "matches": match,
            "before": view(before), "fix": view(after), "fixed_release_sha256": digest(fixed), "seconds": clock.seconds}


def admin_side(seed: int) -> dict:
    """What the admin holds next to the four files: plan, policy, public KG and its identity table, in code space.

    Built in memory from the v3.1 data; nothing here is written out."""
    _, data = load_dataset(V3_1_OUTPUT / str(seed))
    directory = _employee_directory(data["source.json"], seed)
    codes = {employee: code for employee, (_, code) in directory.items()}
    identity = [{"employee_id": codes.get(row["employee_id"]) if row["employee_id"] is not None else None,
                 "pub_id": row["pub_id"]} for row in data["evaluation/public_identity.json"]]
    return {"plan.json": data["plan.json"], "policy/policy.json": data["policy/policy.json"],
            "employee_names": {code: name for name, code in directory.values()},
            "evaluation/public_identity.json": identity,
            "public_web/entity_aliases.json": data["public_web/entity_aliases.json"],
            **{f"public_web/{exposure}.json": data[f"public_web/{exposure}.json"] for exposure in ATTACK_EXPOSURES}}


def full_mask_identity_refs(mapping: dict[str, str], side: dict) -> tuple[list[dict], list[dict]]:
    """Join by the keys in the uploaded files while retaining the admin's code-based directory untouched."""
    keys = set(mapping.values())
    key_by_code = {code: name for code, name in side["employee_names"].items() if name in keys and code not in keys}
    release_ids = [{"employee_id": named_key, "masked_key": masked} for masked, named_key in sorted(mapping.items())]
    public_ids = [{**row, "employee_id": key_by_code.get(row["employee_id"], row["employee_id"])}
                  for row in side["evaluation/public_identity.json"]]
    return release_ids, public_ids


def full_mask_evaluator(inputs: GatewayInputs, side: dict) -> Evaluator:
    identities, public_ids = full_mask_identity_refs(inputs.mapping, side)
    facts = ({fact for fact in inputs.original if fact[1] in _of(inputs, ORDINARY)},
             {fact for fact in inputs.original if fact[1] in _of(inputs, SENSITIVE)})
    return Evaluator({**side, "evaluation/public_identity.json": public_ids}, inputs.seed, identities=identities, facts=facts)


def check_che_het(inputs: GatewayInputs, *, threshold: float = PERCENT_THRESHOLD, reference: Path | None = None) -> dict:
    """Run the Fix ladder on the four files at every exposure and compare with the stored ladder and percent gate."""
    clock = Clock()
    side = clock("doc_kg_cong_khai", admin_side, inputs.seed)
    evaluate = full_mask_evaluator(inputs, side)
    public_main = side[f"public_web/{MAIN_EXPOSURE}.json"]
    built = {"original": (inputs.release, [])}
    built["generalize"] = clock("fix_buoc_1", generalize, inputs.release)
    built["rare_values"] = clock("fix_buoc_2", drop_rare_values, built["generalize"][0], public_main)
    cells, steps = {}, {}
    for step in STEPS:
        release, changes = built[step]
        task = {"original": "kiem_dinh", "generalize": "fix_buoc_1", "rare_values": "fix_buoc_2"}[step]
        cells[step] = {}
        for exposure in ATTACK_EXPOSURES:
            name = task if exposure == MAIN_EXPOSURE else f"{task}_muc_{exposure}"
            cells[step][exposure] = clock(name, lambda: cell(evaluate(release, exposure, f"{LEVEL}:ladder:{step}")))
        by_relation = {}
        for before, _ in changes:
            by_relation[before[1]] = by_relation.get(before[1], 0) + 1
        steps[step] = {"release_sha256": digest(release), "triples": len(release["triples"]),
                       "ordinary_edges": ordinary_edges(release), "changed": len(changes),
                       "removed": sum(after is None for _, after in changes),
                       "by_relation": dict(sorted(by_relation.items(), key=lambda item: (-item[1], item[0])))}
    folder = reference or REPORTS
    stored = json.loads((folder / f"full_mask_ladder_{inputs.seed}.json").read_bytes())
    gate = json.loads((folder / PERCENT_GATE).read_bytes())["seeds"][str(inputs.seed)]
    ladder_stop = stop_step(cells)
    recomputed = {**stored, "cells": cells, "steps": steps, "stop": ladder_stop,
                  "result": "pass" if ladder_stop is not None else "fail"}
    gates = regate(recomputed, threshold)
    match = {"cells": _plain(cells) == stored["cells"], "steps": _plain(steps) == stored["steps"],
             "percent_gate": _plain(gates) == gate}
    table = {step: {exposure: {"strongest": cells[step][exposure]["strongest"], "hits": cells[step][exposure]["hits"],
                               "wilson_upper": cells[step][exposure]["wilson_95"][1],
                               "queries": cells[step][exposure]["queries"],
                               "controls": {name: cells[step][exposure]["methods"][name]["hits"]
                                            for name in ("random_global", "random_2hop")},
                               "passed": gates["cells"][step][exposure]["percent_gate"]["passed"]}
                    for exposure in ATTACK_EXPOSURES} for step in STEPS}
    return {"kind": inputs.kind, "seed": inputs.seed, "threshold": threshold, "matches": match, "stop": gates["stop"],
            "result": gates["result"], "cells": table, "seconds": clock.seconds}


CHECKS = {"nhay_cam": check_nhay_cam, "che_het": check_che_het}


def check(folder: Path) -> dict:
    start = time.perf_counter()
    inputs = read_inputs(folder)
    seconds = round(time.perf_counter() - start, 3)
    result = CHECKS[inputs.kind](inputs)
    result["seconds"] = {"doc_4_file": seconds, **result["seconds"]}
    return result


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Xuất 4 file đầu vào Gateway từ dữ liệu công ty giả lập (vùng tin cậy)")
    parser.add_argument("--seed", type=int, action="append", required=True)
    parser.add_argument("--kind", choices=KINDS, action="append", required=True)
    parser.add_argument("--corpus", help=f"Corpus của bản hai khóa (mặc định {DEFAULT_CORPUS})")
    parser.add_argument("--two-key", choices=tuple(TWO_KEY), action="append",
                        help=f"Phiên bản bản hai khóa (mặc định {DEFAULT_TWO_KEY}; v3_2 để tham khảo)")
    parser.add_argument("--out", type=Path, default=OUTPUT)
    parser.add_argument("--check", action="store_true", help="Đọc lại 4 file, chấm và so với kết quả đã lưu")
    args = parser.parse_args(argv)
    failed = False
    for seed in args.seed:
        jobs = [(kind, version) for kind in args.kind
                for version in ((args.two_key or [DEFAULT_TWO_KEY]) if kind == "nhay_cam" else [DEFAULT_TWO_KEY])]
        for kind, version in jobs:
            start = time.perf_counter()
            written = export(seed, kind, args.corpus if kind == "nhay_cam" else None, args.out, version)
            written["seconds"] = round(time.perf_counter() - start, 3)
            print(json.dumps(written, ensure_ascii=False))
            if args.check:
                result = check(Path(written["folder"]))
                failed |= not all(result["matches"].values())
                print(json.dumps(result, ensure_ascii=False))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())

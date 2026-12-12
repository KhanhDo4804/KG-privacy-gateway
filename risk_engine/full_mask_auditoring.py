"""Audit the fully masked release against the attacker's public KG, and generalize its fields.

Runs in the trusted evaluator only: scoring needs the answer key. The release is rebuilt from the simulated
source exactly as **Masking hết** builds it. Each public KG level is merged with it; the nine methods of the paper
predict, for every `ANO_` key, one `PUB_` profile. A prediction is correct when that profile belongs to the same
employee. Aggregates go to `audit.json` beside the private working release; the web reads only those counts, and the
loopback presentation alone reads the confirmed rows.

    python -m risk_engine.full_mask_auditoring fix      # build the generalized release
    python -m risk_engine.full_mask_auditoring audit    # score the active release
    python -m risk_engine.full_mask_auditoring reset    # return to the original release
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from audit_demo.masking import RELEASE_FILES, _mask_graph
from audit_demo.service import DataError
from audit_demo.two_key_public import read_checked
from company_rag.two_key_dataset import STANDARD, destination_for, private_path
from company_rag.v3_dataset import ROOT, json_bytes
from company_rag.v3_graphs import identity_rows

from .scoring import METHODS, build_structures, predict_subject


SEED = 4242
EXPOSURES = ("low", "mid", "high")
GENERALIZE = "generalize"
WORKING_RELEASE = "working_release.json"
AUDIT = "audit.json"
SCHEMA = "gateway.auditoring.full-mask.v1"
PERSON = "public_person"
# Parent edge used to coarsen a value: skill -> skill group, team -> department, commune -> province.
PARENT_EDGES = {"has_skill": "skill_in_group", "member_of_team": "team_in_department",
                "hometown": "commune_in_province", "born_in": "commune_in_province"}
YEAR_RELATIONS = ("joined_year", "graduated_year")


def folder(root: Path = ROOT, seed: int = SEED) -> Path:
    return Path(root) / "data/private/risk_v3_2/auditoring/full_mask" / str(seed)


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, prefix=".pending-", delete=False) as stream:
        temporary = Path(stream.name)
        stream.write(json_bytes(data))
    try:
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def digest(data) -> str:
    return sha256(json_bytes(data)).hexdigest()


def base_release() -> tuple[dict, dict, dict, dict]:
    source, release, _, classes, manifest = _mask_graph("full")
    if manifest["seed"] != SEED:
        raise ValueError("Seed của bản che hết khác seed kiểm toán.")
    return source, release, classes, manifest


def private_inputs(source_fingerprint: dict, root: Path = ROOT) -> dict:
    """Answer keys and public KGs of the published dataset, each checked against its manifest hash."""
    data = private_path(Path(root) / destination_for(SEED, STANDARD).relative_to(ROOT))
    manifest = read_checked(data, "manifest.json")
    files = manifest["files"]
    if manifest["seed"] != SEED or files["source.json"] != source_fingerprint:
        raise ValueError("Bản che hết không dựng từ cùng nguồn với bộ dữ liệu đã phát hành.")

    def read(name):
        return read_checked(data, name, files[name]["sha256"])

    return {
        "public_identity": read("evaluation/public_identity.json"),
        "identities": read("evaluation/identities.json"),
        "public": {exposure: read(f"public_web/{exposure}.json") for exposure in EXPOSURES},
        "public_sha256": {exposure: files[f"public_web/{exposure}.json"]["sha256"] for exposure in EXPOSURES},
    }


# Fixes ---------------------------------------------------------------------------------------------------------

def _apply(release: dict, changes: list[tuple], extra=()) -> dict:
    facts = set(map(tuple, release["triples"]))
    removed = {before for before, _ in changes}
    if not removed <= facts:
        raise ValueError("Bản sửa có triple không thuộc bản che hết.")
    result = (facts - removed) | {after for _, after in changes if after is not None}
    nodes = {node["id"]: node for node in [*release["nodes"], *extra]}
    used = {node for head, _, tail in result for node in (head, tail)} | {
        key for key, node in nodes.items() if node["key_role"] == "masked"}
    return {"nodes": [nodes[key] for key in sorted(used)], "triples": sorted(result)}


def generalize(release: dict) -> tuple[dict, list[tuple]]:
    """Coarsen the fields an attacker finds in public profiles: one level up in the release's own catalogue."""
    facts = sorted(map(tuple, release["triples"]))
    masked = {node["id"] for node in release["nodes"] if node["key_role"] == "masked"}
    parents = defaultdict(dict)
    for head, relation, tail in facts:
        for field, parent_edge in PARENT_EDGES.items():
            if relation == parent_edge:
                parents[field][head] = tail
    extra = {}
    changes = []
    for head, relation, tail in facts:
        if head not in masked:
            continue
        replacement = None
        if relation in PARENT_EDGES:
            replacement = parents[relation].get(tail)
        elif relation in YEAR_RELATIONS and tail.startswith("YEAR_") and tail[5:].isdigit():
            start = int(tail[5:]) // 3 * 3
            replacement = f"YEAR_RANGE_{start}_{start + 2}"
            extra[replacement] = {"id": replacement, "label": f"{start}–{start + 2}", "type": "year_range",
                                  "key_role": "value"}
        if replacement is not None and replacement != tail:
            changes.append(((head, relation, tail), (head, relation, replacement)))
    return _apply(release, changes, extra.values()), changes


def change_summary(release: dict, changes: list[tuple], classes: dict) -> dict:
    masked = {node["id"] for node in release["nodes"] if node["key_role"] == "masked"}
    ordinary = sum(1 for head, relation, _ in map(tuple, release["triples"])
                   if head in masked and classes.get(relation) == "ordinary")
    by_relation = Counter(before[1] for before, _ in changes)
    return {"changed": len(changes), "removed": sum(after is None for _, after in changes),
            "generalized": sum(after is not None for _, after in changes), "ordinary_triples": ordinary,
            "retained_ordinary_fraction": (ordinary - len(changes)) / ordinary if ordinary else None,
            "by_relation": dict(sorted(by_relation.items(), key=lambda row: (-row[1], row[0])))}


# Audit ---------------------------------------------------------------------------------------------------------

def merged_graph(release: dict, public: dict) -> dict:
    nodes = {node["id"]: node for node in release["nodes"]}
    for node in public["nodes"]:
        known = nodes.setdefault(node["id"], node)
        if known["type"] != node["type"]:
            raise ValueError("Node chung giữa bản che hết và KG công khai khác kiểu.")
    triples = set(map(tuple, release["triples"])) | set(map(tuple, public["triples"]))
    return {"nodes": nodes, "triples": sorted(triples)}


def gold_profiles(source: dict, inputs: dict) -> tuple[dict, dict]:
    """Masked key -> its employee's public profiles, and masked key -> employee name (trusted zone only)."""
    aliases = {row["employee_id"]: row["masked_key"] for row in identity_rows(source, (SEED, "full-masking"))}
    gold = defaultdict(set)
    for row in inputs["public_identity"]:
        if row["employee_id"] in aliases:
            gold[aliases[row["employee_id"]]].add(row["pub_id"])
    names = {aliases[row["employee_id"]]: row["identified_key"] for row in inputs["identities"]
             if row["employee_id"] in aliases}
    return gold, names


def audit_release(release: dict, public: dict, classes: dict, gold: dict, names: dict, labels: dict,
                  context: str) -> tuple[dict, list[dict]]:
    graph = merged_graph(release, public)
    nodes = graph["nodes"]
    targets = sorted(key for key, node in nodes.items() if node["key_role"] == "masked")
    candidates = sorted(key for key, node in nodes.items() if node["type"] == PERSON)
    sensitive = {key for key, kind in classes.items() if kind == "sensitive"}
    structures = build_structures({"entities": list(nodes.values()), "triples": graph["triples"],
                                   "candidates": {PERSON: candidates}})[PERSON] if candidates else None
    own = defaultdict(set)
    reach = defaultdict(set)
    for head, relation, tail in graph["triples"]:
        if nodes[head]["key_role"] == "masked":
            own[head].add((relation, tail))
        elif nodes[head]["type"] == PERSON:
            reach[head].add((relation, tail))
    sensitive_facts = {key: sum(relation in sensitive for relation, _ in own[key]) for key in targets}

    hits, answered, disclosed = Counter(), Counter(), Counter()
    violations = 0
    rows = []
    for target in targets:
        profiles = gold.get(target, set())
        values = {tail for _, tail in own[target]}
        violations += any(values & {tail for _, tail in reach[profile]} for profile in profiles)
        if structures is None:
            continue
        predictions, _ = predict_subject(structures, target, PERSON, SEED, context)
        correct = defaultdict(list)
        for method in METHODS:
            guess = predictions[method]["prediction"]
            answered[method] += guess is not None
            if guess is not None and guess in profiles:
                hits[method] += 1
                disclosed[method] += sensitive_facts[target]
                correct[guess].append(method)
        for profile, methods in sorted(correct.items()):
            shared = sorted(own[target] & reach[profile])
            rows.append({"masked_key": target, "profile": profile, "identified_key": names.get(target, ""),
                         "methods": methods,
                         "shared_anchors": [{"relation": relation, "label": labels.get(value, value)}
                                            for relation, value in shared]})
    subjects = len(targets)
    methods = {method: {"hits": hits[method], "answered": answered[method],
                        "rho": hits[method] / subjects if subjects else None,
                        "sensitive_facts_disclosed": disclosed[method]} for method in METHODS}
    return {"subjects": subjects, "candidates": len(candidates), "violations": violations,
            "sensitive_facts": sum(sensitive_facts.values()), "methods": methods}, rows


def read_working(root: Path = ROOT, base_sha256: str | None = None) -> dict | None:
    path = folder(root)
    if not (path / WORKING_RELEASE).is_file():
        return None
    data = read_checked(path, WORKING_RELEASE)
    fixes = data.get("fixes") or {}
    generalized = fixes.get(GENERALIZE)
    if (data.get("schema") != SCHEMA or data.get("seed") != SEED or generalized is None
            or generalized["graph_sha256"] != digest(generalized["graph"])
            or data.get("release_sha256") != digest({fix: entry["graph_sha256"] for fix, entry in fixes.items()})
            or (base_sha256 is not None and data.get("parent_sha256") != base_sha256)):
        raise ValueError("Bản đã Fix không khớp bản che hết hiện tại.")
    # Older working releases also stored a second variant. Audit only the generalized graph.
    return {**data, "release_sha256": digest({GENERALIZE: generalized["graph_sha256"]}),
            "fixes": {GENERALIZE: generalized}}


def run_reset(root: Path = ROOT) -> dict:
    path = private_path(folder(root))
    (path / WORKING_RELEASE).unlink(missing_ok=True)
    (path / AUDIT).unlink(missing_ok=True)
    return {"fixed": False}


def run_fix(root: Path = ROOT) -> dict:
    """Build the generalized graph from the original release."""
    _, release, classes, manifest = base_release()
    base_sha256 = manifest["files"][RELEASE_FILES["full"]]["sha256"]
    graph, changes = generalize(release)
    graph_sha256 = digest(graph)
    summary = change_summary(release, changes, classes)
    fixed = {"graph_sha256": graph_sha256, "graph": graph, "changes": summary,
             "changed_triples": [[list(before), list(after)] for before, after in changes]}
    path = private_path(folder(root))
    write_json(path / WORKING_RELEASE, {
        "schema": SCHEMA, "seed": SEED, "parent_sha256": base_sha256,
        "release_sha256": digest({GENERALIZE: graph_sha256}), "fixes": {GENERALIZE: fixed},
    })
    (path / AUDIT).unlink(missing_ok=True)
    return {"fixed": True, "changes": {GENERALIZE: summary}}


def run_audit(root: Path = ROOT) -> dict:
    source, release, classes, manifest = base_release()
    base_sha256 = manifest["files"][RELEASE_FILES["full"]]["sha256"]
    working = read_working(root, base_sha256)
    inputs = private_inputs(manifest["files"]["source.json"], root)
    gold, names = gold_profiles(source, inputs)
    labels = {row["id"]: row["label"] for row in source["entities"]}
    fix = working["fixes"][GENERALIZE] if working else None
    if fix:
        labels.update({row["id"]: row["label"] for row in fix["graph"]["nodes"] if row["type"] == "year_range"})

    def audit(graph, stage):
        cells, rows = {}, {}
        for exposure in EXPOSURES:
            cells[exposure], rows[exposure] = audit_release(
                graph, inputs["public"][exposure], classes, gold, names, labels, f"full:{stage}:{exposure}")
            cells[exposure]["public_sha256"] = inputs["public_sha256"][exposure]
        return cells, rows

    if fix:
        cells, rows = audit(fix["graph"], GENERALIZE)
        before, after = None, {GENERALIZE: cells}
        reports = {GENERALIZE: rows}
    else:
        before, rows = audit(release, "none")
        after, reports = None, {"before": rows}
    result = {
        "schema": SCHEMA, "seed": SEED, "base_sha256": base_sha256,
        "release_sha256": working["release_sha256"] if working else base_sha256,
        "fixed": working is not None,
        "changes": {GENERALIZE: fix["changes"]} if fix else None,
        "before": before, "after": after, "rows": reports,
    }
    write_json(private_path(folder(root)) / AUDIT, result)
    return {key: value for key, value in result.items() if key != "rows"}


def read_audit(root: Path = ROOT, *, include_rows: bool = False) -> dict:
    """The audit written for the release in use. Raises when it belongs to another release."""
    _, _, _, manifest = base_release()
    base_sha256 = manifest["files"][RELEASE_FILES["full"]]["sha256"]
    working = read_working(root, base_sha256)
    data = read_checked(folder(root), AUDIT)
    expected = working["release_sha256"] if working else base_sha256
    if data.get("schema") != SCHEMA or data.get("base_sha256") != base_sha256 or data.get("release_sha256") != expected:
        raise DataError("Kết quả kiểm toán không khớp bản che hết đang dùng. Hãy bấm Audit lại.", 409)
    cells = [*(data.get("before") or {}).values(), *(cell for fix in (data.get("after") or {}).values() for cell in fix.values())]
    for cell in cells:
        for method in METHODS:
            hits = cell["methods"][method]["hits"]
            if type(hits) is not int or not 0 <= hits <= cell["subjects"]:
                raise ValueError("Số liệu kiểm toán không hợp lệ.")
    return data if include_rows else {key: value for key, value in data.items() if key != "rows"}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Kiểm toán bản che hết với KG công khai (vùng tin cậy)")
    parser.add_argument("operation", choices=("audit", "fix", "reset"))
    args = parser.parse_args(argv)
    result = {"audit": run_audit, "fix": run_fix, "reset": run_reset}[args.operation]()
    print(json.dumps({key: value for key, value in result.items() if key in ("fixed", "changes")}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

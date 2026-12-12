"""Write confirmed audit and repair results in the offline evaluator's private directory."""

from collections import Counter
from hashlib import sha256
import json

from audit_demo.service import DataError
from audit_demo.two_key_public import PUBLIC_RELATIVE, read_checked
from company_rag.two_key_dataset import (
    STANDARD, apply_move, build_base, dataset_configuration, destination_for, move_pools, private_path, read_dataset,
)
from company_rag.v3_dataset import ROOT, json_bytes

from .experiment import write_json
from .scoring import METHODS, build_structures, predict_subject
from .two_key_experiment import RANDOM, score_graph
from .two_key_policy import quarantine_misfiled_edges


AUDITORING_CORPORA = ("05", "10", "15")
WORKING_RELEASE = "working_release.json"
WORKING_AUDIT = "working_audit.json"


def auditoring_folder(root, seed, variant=STANDARD):
    return root / "data/private/risk_v3_2/auditoring" / variant / str(seed)


def artifact_hash(data):
    return sha256(json_bytes(data)).hexdigest()


def _save_working_release(seed, variant, labels, corpora):
    path = private_path(auditoring_folder(ROOT, seed, variant) / WORKING_RELEASE)
    write_json(path, {"schema": "gateway.auditoring.working-release.v1", "seed": seed,
                      "policy_sha256": artifact_hash(labels), "corpora": corpora})


def _working_corpus(graph, parent_sha256, labels, quarantined):
    employees = {node["id"] for node in graph["nodes"] if node["type"] == "employee"}
    unknown = {relation for head, relation, tail in graph["triples"]
               if (head in employees or tail in employees)
               and labels.get(relation) not in {"regular", "sensitive", "hierarchy"}}
    return {"graph_sha256": artifact_hash(graph), "parent_sha256": parent_sha256, "graph": graph,
            "quarantined": quarantined, "unclassified_relations": sorted(unknown)}


def _confirmed_rows(outcomes, identities):
    names = {row["masked_key"]: row["identified_key"] for row in identities}
    rows = []
    for target, results in outcomes.items():
        methods = [method for method in METHODS if results[method]["hit"]]
        if methods:
            rows.append({"masked_key": target, "identified_key": names[target], "methods": methods})
    return rows


def prepare_auditoring_reveal(seed, variant, corpus):
    manifest, files = read_dataset(destination_for(seed, variant))
    relative = f"release/{corpus}.json"
    if relative not in files:
        raise ValueError("Corpus không thuộc bản phát hành đã chốt.")

    identities = json.loads(files["evaluation/identities.json"])
    outcomes, _ = score_graph(json.loads(files[relative]), identities, seed, corpus)
    rows = _confirmed_rows(outcomes, identities)

    path = private_path(auditoring_folder(ROOT, seed, variant) / f"{corpus}.json")
    write_json(path, {
        "schema": "gateway.auditoring.identities.v1",
        "seed": seed, "corpus": corpus, "graph_sha256": manifest["files"][relative]["sha256"],
        "subjects": len(outcomes), "rows": rows,
    })
    return {"file": str(path), "subjects": len(outcomes), "confirmed": len(rows)}


def _demo_identities(seed, variant, releases):
    """Load optional ground truth for matching demo releases only."""
    folder = private_path(destination_for(seed, variant))
    try:
        manifest = read_checked(folder, "manifest.json")
        files = manifest["files"]
        if any(files[f"release/{corpus}.json"]["sha256"] != digest for corpus, digest in releases.items()):
            return None
        path = "evaluation/identities.json"
        identities = read_checked(folder, path, files[path]["sha256"])
        return {row["masked_key"]: row["identified_key"] for row in identities}
    except (DataError, KeyError, TypeError):
        return None


def _audit_repaired_graph(graph, seed, corpus, identities=None):
    employees = [node for node in graph["nodes"] if node["type"] == "employee"]
    candidates = [node["id"] for node in employees if node["key_role"] == "identified"]
    targets = sorted(node["id"] for node in employees if node["key_role"] == "masked")
    if not targets or not candidates:
        raise ValueError("Đồ thị cần có tập khóa che và tập khóa tên để kiểm toán lại.")
    if identities is not None and (set(identities) != set(targets) or not set(identities.values()) <= set(candidates)):
        identities = None

    structures = build_structures({"entities": graph["nodes"], "triples": graph["triples"],
                                   "candidates": {"employee": candidates}})["employee"]
    structural_subjects = 0
    signals = Counter()
    hits = Counter()
    rows = []
    for target in targets:
        predictions, _ = predict_subject(structures, target, "employee", seed, corpus)
        structural = [method for method, result in predictions.items()
                      if method not in RANDOM and result["scored_candidates"] > 0]
        structural_subjects += bool(structural)
        signals.update(structural)
        signals.update(method for method in RANDOM if predictions[method]["prediction"] is not None)
        if identities is not None:
            actual = identities[target]
            matched = [method for method in METHODS if predictions[method]["prediction"] == actual]
            if matched:
                hits.update(matched)
                rows.append({"masked_key": target, "identified_key": actual, "methods": matched})

    methods = {method: {"signals": signals[method], "hits": hits[method] if identities is not None else None}
               for method in METHODS}
    return {"subjects": len(targets), "methods": methods, "structural_subjects": structural_subjects, "rows": rows}


def prepare_auditoring_fix(seed, variant):
    public = ROOT / PUBLIC_RELATIVE
    catalog = read_checked(public, "catalog.json")
    entry = catalog["datasets"][str(seed)]
    if entry.get("variant", STANDARD) != variant:
        raise ValueError("Biến thể yêu cầu chưa được chiếu lên màn Auditoring.")
    entries = entry["corpora"]
    labels = catalog.get("labels", {})
    corpora = {corpus: entries[corpus]["sha256"] for corpus in AUDITORING_CORPORA}
    results = {}

    for corpus, parent_sha256 in corpora.items():
        original = read_checked(public, f"{seed}/release/{corpus}.json", parent_sha256)
        repaired, quarantined = quarantine_misfiled_edges(original, labels)
        results[corpus] = _working_corpus(repaired, parent_sha256, labels, quarantined)

    _save_working_release(seed, variant, labels, results)
    return {"seed": seed, "corpora": len(results)}


def read_working_release(root, seed, catalog, variant=STANDARD):
    folder = auditoring_folder(root, seed, variant)
    if not (folder / WORKING_RELEASE).is_file():
        return None
    data = read_checked(folder, WORKING_RELEASE)
    releases = catalog["datasets"][str(seed)]["corpora"]
    if (data["schema"] != "gateway.auditoring.working-release.v1" or data["seed"] != seed
            or data["policy_sha256"] != artifact_hash(catalog.get("labels", {}))):
        raise ValueError("Working release uses a different graph policy")
    for corpus in AUDITORING_CORPORA:
        cell = data["corpora"][corpus]
        if (cell["parent_sha256"] != releases[corpus]["sha256"] or cell["graph_sha256"] != artifact_hash(cell["graph"])
                or not isinstance(cell["quarantined"], list)):
            raise ValueError("Working release does not match its corpus")
    return data


def prepare_auditoring_over_masking(seed, variant, corpus):
    if corpus not in AUDITORING_CORPORA:
        raise ValueError("Kịch bản over-masking không hợp lệ.")
    public = ROOT / PUBLIC_RELATIVE
    catalog = read_checked(public, "catalog.json")
    entry = catalog["datasets"][str(seed)]
    if entry.get("variant", STANDARD) != variant:
        raise ValueError("Biến thể yêu cầu chưa được chiếu lên màn Auditoring.")
    entries = entry["corpora"]
    labels = catalog["labels"]

    _, files = read_dataset(destination_for(seed, variant))
    plan, scenarios = dataset_configuration(json.loads(files["plan.json"]), seed, variant)
    base = build_base(json.loads(files["source.json"]), plan, seed)
    graph, _, stats, _ = apply_move(base, move_pools(base), seed, corpus, scenarios[corpus])
    parent_sha256 = entries[corpus]["sha256"]
    replacement = _working_corpus(graph, parent_sha256, labels, [])
    if replacement["graph_sha256"] != parent_sha256:
        raise ValueError("Đồ thị vừa MOVE không khớp với kịch bản đã công bố.")

    working = read_working_release(ROOT, seed, catalog, variant)
    corpora = dict(working["corpora"]) if working else {}
    for key in AUDITORING_CORPORA:
        if key != corpus and key not in corpora:
            digest = entries[key]["sha256"]
            original = read_checked(public, f"{seed}/release/{key}.json", digest)
            corpora[key] = _working_corpus(original, digest, labels, [])
    corpora[corpus] = replacement
    _save_working_release(seed, variant, labels, corpora)
    return {"corpus": corpus, "moved_triples": stats["moved_edges"]}


def prepare_auditoring_current_audit(seed, variant):
    catalog = read_checked(ROOT / PUBLIC_RELATIVE, "catalog.json")
    working = read_working_release(ROOT, seed, catalog, variant)
    if working is None:
        raise ValueError("Chưa có bản dữ liệu đã sửa để kiểm toán.")
    corpora = working["corpora"]
    identities = _demo_identities(seed, variant, {corpus: row["parent_sha256"] for corpus, row in corpora.items()})
    results = {
        corpus: {
            "schema": "gateway.auditoring.identities.v1", "seed": seed, "corpus": corpus,
            "graph_sha256": corpora[corpus]["graph_sha256"],
            **_audit_repaired_graph(corpora[corpus]["graph"], seed, corpus, identities),
        } for corpus in AUDITORING_CORPORA
    }
    path = private_path(auditoring_folder(ROOT, seed, variant) / WORKING_AUDIT)
    write_json(path, {"schema": "gateway.auditoring.working-audit.v1", "seed": seed,
                      "release_sha256": artifact_hash(working), "corpora": results})
    return {"seed": seed, "corpora": len(results)}

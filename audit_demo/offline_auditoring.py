"""Embed confirmed findings in the offline loopback presentation only."""

from collections import Counter
import json
import re

from risk_engine.scoring import METHODS
from risk_engine.two_key_auditoring import WORKING_AUDIT, artifact_hash, auditoring_folder, read_working_release
from risk_engine.two_key_policy import rule_witnesses

from .auditoring import AUDIT_SEED, published_corpus
from .over_masking import CORPORA
from .service import DataError
from .two_key_public import PUBLIC_RELATIVE, read_checked


def _confirmed_report(report, published):
    corpus = published["corpus"]
    graph_sha256 = published["graph_sha256"]
    subjects = published["subjects"]
    source_rows = report["rows"]
    if (report["schema"] != "gateway.auditoring.identities.v1" or report["seed"] != AUDIT_SEED
            or report["corpus"] != corpus or report["graph_sha256"] != graph_sha256
            or report["subjects"] != subjects or not isinstance(source_rows, list) or len(source_rows) > subjects):
        raise ValueError("Report does not match this release")

    rows = []
    keys = set()
    hits = Counter()
    valid_methods = set(METHODS)
    for row in source_rows:
        masked_key, name, methods = row["masked_key"], row["identified_key"], row["methods"]
        if (not re.fullmatch(r"ANO_[0-9]+", masked_key) or masked_key in keys
                or not isinstance(name, str) or not name.strip()
                or not isinstance(methods, list) or not methods or not set(methods) <= valid_methods
                or len(set(methods)) != len(methods)):
            raise ValueError("Invalid confirmed finding")
        keys.add(masked_key)
        hits.update(methods)
        rows.append({"masked_key": masked_key, "identified_key": name, "methods": methods})
    if any(hits[method] != published["methods"][method]["hits"] for method in METHODS):
        raise ValueError("Report does not match confirmed totals")
    return {"graph_sha256": graph_sha256, "subjects": subjects, "rows": rows}


def _add_shared_anchors(report, graph, labels):
    labels_by_node = {node["id"]: node["label"] for node in graph["nodes"]}
    by_key = {}
    for witness in rule_witnesses(graph, report["rows"], ()):
        anchors = []
        for claim in witness["common_neighbors"]:
            # Prefer the regular relationship on the masked key when it shares the anchor.
            relation = min((relation for relation, _ in claim["masked_edges"]),
                           key=lambda relation: (labels.get(relation) != "regular", relation))
            anchors.append({"label": labels_by_node[claim["node"]], "relation": relation,
                            "misfiled": labels.get(relation) == "regular"})
        by_key[witness["masked_key"]] = sorted(anchors, key=lambda item: (not item["misfiled"], item["label"]))
    for row in report["rows"]:
        row["shared_anchors"] = by_key.get(row["masked_key"], [])


def read_current_audit(root, catalog, working, *, include_reports=False):
    data = read_checked(auditoring_folder(root, AUDIT_SEED), WORKING_AUDIT)
    labels = catalog.get("labels", {})
    if (data["schema"] != "gateway.auditoring.working-audit.v1" or data["seed"] != AUDIT_SEED
            or data["release_sha256"] != artifact_hash(working)):
        raise ValueError("Audit report does not match the working release")

    results = []
    reports = {}
    unclassified = set()
    for corpus in CORPORA:
        cell = data["corpora"][corpus]
        release = working["corpora"][corpus]
        graph_sha256 = release["graph_sha256"]
        subjects = cell["subjects"]
        if graph_sha256 != cell["graph_sha256"] or type(subjects) is not int or subjects <= 0:
            raise ValueError("Audit counts do not match the working corpus")

        if all(cell["methods"][method]["hits"] is None for method in METHODS):
            published = {"corpus": corpus, "graph_sha256": graph_sha256, "subjects": subjects,
                         "methods": {method: {"hits": None, "rho": None} for method in METHODS}}
        else:
            published = published_corpus(corpus, graph_sha256, cell)
            if include_reports:
                report = _confirmed_report(cell, published)
                _add_shared_anchors(report, release["graph"], labels)
                reports[corpus] = report
        for method in METHODS:
            signals = cell["methods"][method]["signals"]
            hits = published["methods"][method]["hits"]
            if type(signals) is not int or not 0 <= signals <= subjects or (hits is not None and hits > signals):
                raise ValueError("Invalid audit counts")
            published["methods"][method]["signals"] = signals

        results.append(published)
        unclassified.update(release["unclassified_relations"])
    return {"summary": {"seed": AUDIT_SEED, "corpora": results, "unclassified_relations": sorted(unclassified)},
            "reports": reports}


def _offline_auditoring_data(root):
    folder = auditoring_folder(root, AUDIT_SEED)
    public = root / PUBLIC_RELATIVE
    try:
        catalog = read_checked(public, "catalog.json")
        releases = catalog["datasets"][str(AUDIT_SEED)]["corpora"]
        labels = catalog.get("labels", {})
    except (DataError, KeyError, TypeError):
        return {"reports": {}}

    try:
        working = read_working_release(root, AUDIT_SEED, catalog)
        if working is not None:
            return read_current_audit(root, catalog, working, include_reports=True)
    except (DataError, KeyError, TypeError, ValueError):
        return {"reports": {}}

    results = []
    reports = {}
    for corpus in CORPORA:
        try:
            cell = read_checked(public, f"{AUDIT_SEED}/metrics/{corpus}.json")["cells"]["none"]
            published = published_corpus(corpus, releases[corpus]["sha256"], cell)
        except (DataError, KeyError, TypeError, ValueError):
            continue
        results.append(published)
        try:
            report = _confirmed_report(read_checked(folder, f"{corpus}.json"), published)
        except (DataError, KeyError, TypeError, ValueError):
            continue
        reports[corpus] = report
        try:
            graph = read_checked(public, f"{AUDIT_SEED}/release/{corpus}.json", published["graph_sha256"])
            _add_shared_anchors(report, graph, labels)
        except (DataError, KeyError, TypeError, ValueError):
            # A missing projection leaves the confirmed list available without graph evidence.
            continue

    return {"summary": {"seed": AUDIT_SEED, "corpora": results}, "reports": reports}


def offline_auditoring_html(index, root):
    data = _offline_auditoring_data(root)
    json_data = json.dumps(data, separators=(",", ":")).replace("<", "\\u003c")
    data_element = f'<script type="application/json" id="offline-auditoring-reports">{json_data}</script>'
    return index.read_text(encoding="utf-8").replace("</head>", f"{data_element}\n</head>", 1)

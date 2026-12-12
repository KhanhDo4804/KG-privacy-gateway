"""Build masked graphs from the same simulated source and relationship policy."""
from __future__ import annotations

from collections import Counter

from company_rag.source_triples import build_source_triples
from company_rag.two_key_dataset import build_base
from company_rag.v3_dataset import fingerprint, json_bytes
from company_rag.v3_graphs import identity_rows

from .service import DataError
from .source_triples import build_simulated_source, triple_page


RELEASE_FILES = {"two-key": "release/00.json", "full": "release/full.json"}


def _full_graph(source, definition, seed):
    collaboration = definition["collaboration"]
    ordinary = set(definition["ordinary_relations"]) | definition["derived_ordinary_relations"].keys()
    if collaboration["enabled"]:
        ordinary.add(collaboration["relation"])
    included = ordinary | set(definition["sensitive_relations"])

    # Derive a separate set of synthetic aliases for this mode.
    aliases = {row["employee_id"]: row["masked_key"] for row in identity_rows(source, (seed, "full-masking"))}
    catalog = {row["id"]: row["type"] for row in source["entities"]}
    masked = set(aliases.values())
    if masked & catalog.keys():
        raise ValueError("Mã masking trùng với mã danh mục.")

    source_triples = build_source_triples(source, include_collaboration=collaboration["enabled"])
    triples = {(aliases.get(head, head), relation, aliases.get(tail, tail))
               for head, relation, tail in source_triples if relation in included}
    triples.update(map(tuple, source["hierarchy_triples"]))
    used = masked | {node for head, _, tail in triples for node in (head, tail)}
    nodes = [{"id": node, "label": node, "type": "employee" if node in masked else catalog[node],
              "key_role": "masked" if node in masked else "value"} for node in sorted(used)]
    return {"nodes": nodes, "triples": sorted(triples)}, ordinary


def _mask_graph(mode):
    plan, source, manifest = build_simulated_source()
    if mode == "two-key":
        release = build_base(source, plan, manifest["seed"])
        graph = {"nodes": release.nodes, "triples": release.triples}
        ordinary = release.ordinary_relations
    else:
        graph, ordinary = _full_graph(source, plan["release"], manifest["seed"])
    manifest["files"][RELEASE_FILES[mode]] = fingerprint(json_bytes(graph))
    types = {node["id"]: node["key_role"] if node["key_role"] != "value" else node["type"] for node in graph["nodes"]}
    classes = dict.fromkeys(ordinary, "ordinary")
    classes.update(dict.fromkeys(plan["release"]["sensitive_relations"], "sensitive"))
    return source, graph, types, classes, manifest


def build_masking_summary(mode: str) -> dict:
    _, graph, types, classes, manifest = _mask_graph(mode)
    keys = Counter(node["key_role"] for node in graph["nodes"])
    counts: Counter[tuple[str, str, str]] = Counter()
    totals: Counter[str] = Counter()
    nodes: set[str] = set()
    for head, relation, tail in graph["triples"]:
        if relation in classes:
            counts[relation, types[head], types[tail]] += 1
            totals[classes[relation]] += 1
            nodes.update((head, tail))

    return {
        "nodes": len(nodes),
        "triples": sum(totals.values()),
        "relation_count": len({relation for relation, _, _ in counts}),
        "relations": [
            {"relation": relation, "subject_type": subject_type, "target_type": target_type,
             "triples": total, "classification": classes[relation]}
            for (relation, subject_type, target_type), total in sorted(counts.items())
        ],
        "masking": {
            "identified_keys": keys["identified"], "masked_keys": keys["masked"],
            "ordinary_triples": totals["ordinary"], "sensitive_triples": totals["sensitive"],
        },
        "manifest": manifest,
    }


def masking_page(mode: str, *, graph_sha256: str, relation: str, subject_type: str, target_type: str,
                 offset: int, limit: int) -> dict:
    source, graph, types, classes, manifest = _mask_graph(mode)
    if manifest["files"][RELEASE_FILES[mode]]["sha256"] != graph_sha256:
        raise DataError("Bản masking đã thay đổi. Hãy mask lại trước khi xem chi tiết.", 409)
    if relation not in classes:
        raise DataError("Relationship không có trong hai nhóm sau masking.", 404)
    labels = {row["id"]: row["label"] for row in source["entities"] if row["id"] in types}
    return triple_page(graph["triples"], types, labels, relation=relation, subject_type=subject_type,
                       target_type=target_type, offset=offset, limit=limit)

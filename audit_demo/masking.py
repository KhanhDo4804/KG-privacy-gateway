"""Build masked graphs from the same simulated source and relationship policy."""
from __future__ import annotations

from company_rag.source_triples import build_source_triples
from company_rag.two_key_dataset import build_base
from company_rag.v3_dataset import fingerprint, json_bytes
from company_rag.v3_graphs import identity_rows

from .source_triples import build_simulated_source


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

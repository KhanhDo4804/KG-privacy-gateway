"""Build the simulated source graph and project its summary or audit rows."""
from __future__ import annotations

from collections import Counter, defaultdict
import json

from company_rag.source_triples import Triple, build_source_triples
from company_rag.two_key_dataset import PLAN
from company_rag.v3_dataset import GEOGRAPHY, fingerprint, json_bytes
from company_rag.v3_source import build_source

from .service import DataError


# The summary endpoint includes examples only for these catalog relations.
EXAMPLE_TYPES = {
    "commune_in_province": ("commune", "province"),
    "department_in_branch": ("department", "branch"),
    "skill_in_group": ("skill", "skill_group"),
    "team_in_department": ("team", "department"),
}


def build_simulated_source() -> tuple[dict, dict, dict]:
    plan_bytes = PLAN.read_bytes()
    geography_bytes = GEOGRAPHY.read_bytes()
    plan = json.loads(plan_bytes)
    seed = plan["default_seed"]
    source = build_source(plan, json.loads(geography_bytes), seed)
    manifest = {
        "seed": seed,
        "files": {
            "plan.json": fingerprint(plan_bytes), "geography.json": fingerprint(geography_bytes),
            "source.json": fingerprint(json_bytes(source)),
        },
    }
    return plan, source, manifest


def _build_source_graph() -> tuple[dict, list[Triple], dict]:
    plan, source, manifest = build_simulated_source()
    triples = build_source_triples(source, include_collaboration=plan["release"]["collaboration"]["enabled"])
    manifest["files"]["source_triples.json"] = fingerprint(json_bytes(triples))
    return source, triples, manifest


def _source_nodes(source: dict) -> tuple[dict, dict[str, str]]:
    catalog = {row["id"]: row for row in source["entities"]}
    types = {key: row["type"] for key, row in catalog.items()}
    types.update(dict.fromkeys((employee["id"] for employee in source["employees"]), "employee"))
    return catalog, types


def build_source_triple_summary() -> dict:
    source, triples, manifest = _build_source_graph()
    catalog, types = _source_nodes(source)
    used_nodes: set[str] = set()
    counts: Counter[tuple[str, str, str]] = Counter()
    examples: dict[tuple[str, str, str], list[dict]] = defaultdict(list)
    for subject, relation, target in triples:
        used_nodes.update((subject, target))
        pair = (types[subject], types[target])
        key = (relation, *pair)
        counts[key] += 1
        if EXAMPLE_TYPES.get(relation) == pair:
            examples[key].append({"subject": catalog[subject]["label"], "target": catalog[target]["label"]})

    return {
        "nodes": len(used_nodes),
        "triples": len(triples),
        "relation_count": len({relation for relation, _, _ in counts}),
        "relations": [
            {"relation": relation, "subject_type": subject_type, "target_type": target_type,
             "triples": total, "examples": examples.get((relation, subject_type, target_type), [])}
            for (relation, subject_type, target_type), total in sorted(counts.items())
        ],
        "manifest": manifest,
    }


def source_triple_page(*, graph_sha256: str, relation: str, subject_type: str, target_type: str,
                       offset: int, limit: int, include_employee_names: bool = False) -> dict:
    source, triples, manifest = _build_source_graph()
    if manifest["files"]["source_triples.json"]["sha256"] != graph_sha256:
        raise DataError("Bản dựng nguồn đã thay đổi. Hãy dựng lại trước khi xem chi tiết.", 409)

    catalog, types = _source_nodes(source)
    labels = {key: row["label"] for key, row in catalog.items()}
    if include_employee_names:
        labels.update((employee["id"], employee["full_name"]) for employee in source["employees"])
    return triple_page(triples, types, labels,
                       relation=relation, subject_type=subject_type, target_type=target_type, offset=offset, limit=limit)


def triple_page(triples: list[Triple], types: dict[str, str], labels: dict[str, str], *, relation: str,
                subject_type: str, target_type: str, offset: int, limit: int) -> dict:
    matches = [(head, tail) for head, predicate, tail in triples
               if predicate == relation and types[head] == subject_type and types[tail] == target_type]
    if not matches:
        raise DataError("Relationship không tồn tại trong bản dựng.", 404)

    def node(key: str) -> dict:
        return {"id": key, "label": labels.get(key, key)}

    return {"total": len(matches), "rows": [
        {"head": node(head), "tail": node(tail)} for head, tail in matches[offset:offset + limit]
    ]}

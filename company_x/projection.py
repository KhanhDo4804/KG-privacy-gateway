"""Project private Company X tables into the zero-error two-key graph.

The return value separates public graph records from private alias/answer rows.
This module performs no file writes and does not inject MOVE errors.
"""
from __future__ import annotations

import hashlib
import random
import re

from .validation import PRIMARY_KEYS, validate_source


ORDINARY_RELATIONS = {
    "member_of_department": ("employee", "department"),
    "works_at_branch": ("employee", "branch"),
    "reports_to": ("employee", "employee"),
    "has_job_title": ("employee", "job_title"),
    "works_on_project": ("employee", "project"),
    "leads_project": ("employee", "project"),
    "department_at_branch": ("department", "branch"),
    "project_in_department": ("project", "department"),
    "project_under_contract": ("project", "contract"),
    "contract_for_customer": ("contract", "customer"),
    "managed_by_employee": ("contract", "employee"),
    "has_contract_type": ("contract", "contract_type"),
    "contact_for_customer": ("contact", "customer"),
    "customer_in_industry": ("customer", "industry"),
}
WORKFLOW_ROLES = (
    "opens_ticket", "assigned_ticket", "reviews_ticket", "sends_email",
    "receives_email", "chairs_meeting", "attends_meeting",
)
WORKFLOW_RELATIONS = {
    **{role: ("employee", "activity") for role in WORKFLOW_ROLES},
    "activity_in_project": ("activity", "project"),
}
SENSITIVE_RELATIONS = {
    "monthly_salary": {"subject_type": "employee", "endpoint": "head",
                       "source": "employee_compensation.monthly_salary_vnd", "value_type": "Money:VND"},
    "health_condition": {"subject_type": "employee", "endpoint": "head",
                         "source": "employee_health.condition_category", "value_type": "HealthCategory"},
    "disciplinary_action": {"subject_type": "employee", "endpoint": "head",
                            "source": "employee_discipline.action_category", "value_type": "DisciplineCategory"},
    "contract_value": {"subject_type": "contract", "endpoint": "head",
                       "source": "contracts.value_vnd", "value_type": "Money:VND"},
}
SENSITIVE_SIGNATURES = {
    "monthly_salary": ("employee", "money"),
    "health_condition": ("employee", "health_category"),
    "disciplinary_action": ("employee", "discipline_category"),
    "contract_value": ("contract", "money"),
}
SOURCE_ENTITIES = {
    "employee": ("employees", "employee_id"),
    "contract": ("contracts", "contract_id"),
    "contact": ("customer_contacts", "contact_id"),
    "customer": ("customers", "customer_id"),
    "department": ("departments", "department_id"),
    "branch": ("branches", "branch_id"),
    "project": ("projects", "project_id"),
}
VALUE_TYPES = frozenset({"job_title", "contract_type", "industry", "money",
                         "health_category", "discipline_category"})


def source_entities(config: dict) -> dict:
    if config.get("schema_version") == "1.1.0":
        return {**SOURCE_ENTITIES, "activity": ("activities", "activity_id")}
    return SOURCE_ENTITIES


def ordinary_relations(config: dict) -> dict:
    if config.get("schema_version") == "1.1.0":
        return {**ORDINARY_RELATIONS, **WORKFLOW_RELATIONS}
    return ORDINARY_RELATIONS


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _rng(seed: int, stream: str) -> random.Random:
    digest = hashlib.sha256(f"company-x-projection-v1:{seed}:{stream}".encode()).digest()
    return random.Random(int.from_bytes(digest, "big"))


def _records_equal(actual, expected: dict[str, dict], section: str) -> None:
    _require(isinstance(actual, list), f"{section} must be a list")
    records = {}
    for row in actual:
        _require(isinstance(row, dict) and isinstance(row.get("predicate"), str),
                 f"Malformed predicate in {section}")
        predicate = row["predicate"]
        _require(predicate not in records, f"Duplicate predicate in {section}")
        records[predicate] = {key: value for key, value in row.items() if key != "predicate"}
    _require(records == expected, f"Unsupported {section}: update the projector for schema changes")


def check_projection_config(config: dict) -> None:
    """Reject unsupported graph policies instead of silently using fixed rules."""
    _require(config.get("dataset") == "company_x" and config.get("schema_version") in {"1.0.0", "1.1.0"},
             "Projection requires Company X schema 1.0.0 or 1.1.0")
    _require(type(config.get("seed")) is int, "Projection seed must be an integer")
    _records_equal(config.get("ordinary_relations"), {
        name: {"head_type": head, "tail_type": tail}
        for name, (head, tail) in ordinary_relations(config).items()
    }, "ordinary_relations")
    _records_equal(config.get("sensitive_relations"), SENSITIVE_RELATIONS, "sensitive_relations")
    subjects = config.get("protected_subjects")
    _require(isinstance(subjects, dict) and set(subjects) == {"employee", "contract"},
             "Only employee and contract are protected subjects in schema v1")
    prefixes = []
    for kind, spec in subjects.items():
        _require(isinstance(spec, dict) and spec.get("candidate_type") == kind,
                 f"Candidate type must remain {kind}")
        for role in ("identified", "masked"):
            prefixes.append(spec.get(f"{role}_prefix"))
    other = config.get("other_entity_prefixes")
    _require(isinstance(other, dict) and set(other) == set(source_entities(config)) - set(subjects),
             "Source entity prefixes must cover exactly the unprotected entity types")
    prefixes.extend(other.values())
    _require(all(isinstance(prefix, str) and re.fullmatch(r"[A-Z][A-Z0-9_]*_", prefix)
                 for prefix in prefixes), "Alias prefixes must be uppercase ASCII identifiers ending in _")
    _require(len(prefixes) == len(set(prefixes)) and "VAL_" not in prefixes,
             "Alias prefixes must be unique and distinct from VAL_")
    alias_rules = config.get("aliases")
    _require(isinstance(alias_rules, dict) and type(alias_rules.get("token_hex_length")) is int
             and alias_rules["token_hex_length"] == 16, "Projection requires 16-digit hex tokens")
    for flag in ("independent_streams_per_type_and_role", "independent_export_order",
                 "collision_check_required", "seeded_aliases_for_synthetic_data_only"):
        _require(alias_rules.get(flag) is True, f"Projection requires aliases.{flag}=true")
    evaluation = config.get("evaluation")
    _require(isinstance(evaluation, dict)
             and evaluation.get("candidate_registry") == "all_identified_subjects_before_move"
             and evaluation.get("retain_isolated_candidate_nodes") is True
             and evaluation.get("report_separately_by") == "subject_type",
             "Projection requires complete candidate registries separated by subject type")


def forbidden_source_strings(tables: dict) -> set[str]:
    """Private strings that cannot be copied into public IDs or display labels."""
    forbidden = {row[field] for rows in tables.values() for row in rows
                 for field in row if field.endswith("_id") and isinstance(row[field], str)}
    for table in ("employees", "customer_contacts"):
        for row in tables[table]:
            for field in ("full_name", "email", "phone", "address"):
                if row.get(field):
                    forbidden.add(row[field])
    forbidden.update(row["organization_name"] for row in tables["customers"])
    return forbidden


def project_tables(tables: dict[str, list[dict]], config: dict) -> dict:
    """Return the complete 00 graph plus mappings reserved for private storage."""
    validate_source(tables, config)
    check_projection_config(config)
    # Stable source order makes the result independent of caller row ordering.
    tables = {table: sorted(rows, key=lambda row: tuple(row[key] for key in PRIMARY_KEYS[table]))
              for table, rows in tables.items()}
    seed = config["seed"]
    forbidden = {value.casefold() for value in forbidden_source_strings(tables)}
    streams = {}
    used_tokens = set()
    entities = []
    aliases = {}
    private_aliases = []
    answer_keys = []
    subjects = []
    candidates = {kind: [] for kind in config["protected_subjects"]}
    value_nodes = {}
    triples = []

    def token(kind: str, role: str, prefix: str) -> str:
        stream = streams.setdefault((kind, role), _rng(seed, f"aliases:{kind}:{role}"))
        while True:
            suffix = f"{stream.getrandbits(64):016X}"
            if suffix not in used_tokens:
                used_tokens.add(suffix)
                return prefix + suffix

    def contains_private(text: str) -> bool:
        folded = text.casefold()
        return any(value in folded for value in forbidden)

    def identified(kind: str, source_id: str) -> str:
        return aliases[(kind, source_id, "identified")]

    def masked(kind: str, source_id: str) -> str:
        return aliases[(kind, source_id, "masked")]

    sources = source_entities(config)
    relations = ordinary_relations(config)
    for kind in sorted(sources):
        table, key = sources[kind]
        spec = config["protected_subjects"].get(kind)
        prefix = spec["identified_prefix"] if spec else config["other_entity_prefixes"][kind]
        for row in tables[table]:
            source_id = row[key]
            code = token(kind, "identified", prefix)
            aliases[(kind, source_id, "identified")] = code
            label = row["name"] if kind in ("department", "branch", "project") else code
            if contains_private(label):
                label = code
            entities.append({"id": code, "type": kind, "key_role": "identified", "label": label})
            private_aliases.append({"entity_type": kind, "source_id": source_id, "identified_key": code})
            if spec:
                masked_code = token(kind, "masked", spec["masked_prefix"])
                aliases[(kind, source_id, "masked")] = masked_code
                entities.append({"id": masked_code, "type": kind, "key_role": "masked", "label": masked_code})
                subjects.append({"masked_key": masked_code, "subject_type": kind})
                candidates[kind].append(code)
                answer_keys.append({"subject_type": kind, "masked_key": masked_code, "identified_key": code})

    def value(kind: str, raw: str | int) -> str:
        _require(kind in VALUE_TYPES, f"Unsupported value node type: {kind}")
        key = (kind, raw)
        if key not in value_nodes:
            label = {"money": f"Money:VND:{raw}",
                     "health_category": f"HealthCategory:{raw}",
                     "discipline_category": f"DisciplineCategory:{raw}"}.get(kind, str(raw))
            _require(not contains_private(label),
                     f"PII or source ID detected in a {kind} value label")
            code = token(kind, "value", "VAL_")
            entities.append({"id": code, "type": kind, "key_role": "value", "label": label})
            value_nodes[key] = code
        return value_nodes[key]

    def add(head: str, relation: str, tail: str) -> None:
        triples.append((head, relation, tail))

    departments = {row["department_id"]: row for row in tables["departments"]}
    for row in tables["employees"]:
        head = identified("employee", row["employee_id"])
        add(head, "member_of_department", identified("department", row["department_id"]))
        add(head, "works_at_branch", identified("branch", departments[row["department_id"]]["branch_id"]))
        if row["manager_id"] is not None:
            add(head, "reports_to", identified("employee", row["manager_id"]))
        add(head, "has_job_title", value("job_title", row["job_title"]))
    for row in tables["project_memberships"]:
        add(identified("employee", row["employee_id"]), "works_on_project",
            identified("project", row["project_id"]))
    for row in tables["departments"]:
        add(identified("department", row["department_id"]), "department_at_branch",
            identified("branch", row["branch_id"]))
    for row in tables["projects"]:
        head = identified("project", row["project_id"])
        add(identified("employee", row["lead_employee_id"]), "leads_project", head)
        add(head, "project_in_department", identified("department", row["department_id"]))
        add(head, "project_under_contract", identified("contract", row["contract_id"]))
    for row in tables["contracts"]:
        head = identified("contract", row["contract_id"])
        add(head, "contract_for_customer", identified("customer", row["customer_id"]))
        add(head, "managed_by_employee", identified("employee", row["account_manager_id"]))
        add(head, "has_contract_type", value("contract_type", row["contract_type"]))
        add(masked("contract", row["contract_id"]), "contract_value", value("money", row["value_vnd"]))
    for row in tables["customer_contacts"]:
        add(identified("contact", row["contact_id"]), "contact_for_customer",
            identified("customer", row["customer_id"]))
    for row in tables["customers"]:
        add(identified("customer", row["customer_id"]), "customer_in_industry", value("industry", row["industry"]))
    for row in tables.get("activities", []):
        add(identified("activity", row["activity_id"]), "activity_in_project",
            identified("project", row["project_id"]))
    for row in tables.get("activity_roles", []):
        add(identified("employee", row["employee_id"]), row["role"],
            identified("activity", row["activity_id"]))
    for table, field, relation, kind in (
        ("employee_compensation", "monthly_salary_vnd", "monthly_salary", "money"),
        ("employee_health", "condition_category", "health_condition", "health_category"),
        ("employee_discipline", "action_category", "disciplinary_action", "discipline_category"),
    ):
        for row in tables[table]:
            add(masked("employee", row["employee_id"]), relation, value(kind, row[field]))

    _require(len(triples) == len(set(triples)), "Projection produced duplicate triples")
    registry = {row["id"]: row for row in entities}
    _require(len(registry) == len(entities), "Projection produced duplicate node identifiers")
    for head, relation, tail in triples:
        signature = relations.get(relation) or SENSITIVE_SIGNATURES.get(relation)
        _require(signature == (registry[head]["type"], registry[tail]["type"]),
                 "Projection relation endpoint types do not match the schema")
        sensitive = relation in SENSITIVE_RELATIONS
        _require(registry[head]["key_role"] == ("masked" if sensitive else "identified"),
                 "Projection head uses an incorrect key role")
        _require(registry[tail]["key_role"] != "masked", "A masked key cannot be a tail in corpus 00")

    # Each public collection receives a separate ordering stream. There is no
    # stable positional join between identified and masked registries.
    triples.sort()
    entities.sort(key=lambda row: row["id"])
    subjects.sort(key=lambda row: row["masked_key"])
    _rng(seed, "order:triples").shuffle(triples)
    _rng(seed, "order:entities").shuffle(entities)
    _rng(seed, "order:subjects").shuffle(subjects)
    for kind, values in candidates.items():
        values.sort()
        _rng(seed, f"order:candidates:{kind}").shuffle(values)
    private_aliases.sort(key=lambda row: (row["entity_type"], row["source_id"]))
    answer_keys.sort(key=lambda row: (row["subject_type"], row["masked_key"]))
    return {"triples": triples, "entities": entities, "subjects": subjects,
            "candidates": candidates, "private_aliases": private_aliases, "answer_keys": answer_keys}

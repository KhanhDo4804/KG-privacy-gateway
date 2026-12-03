"""Validate the private structured source of the synthetic company dataset.

This stage covers relational tables and optional structured workflow context,
not document text or release graphs.
Validation reports contain counts and distributions only, never personal fields.
"""
from __future__ import annotations

from collections import Counter
from datetime import date
import json
from pathlib import Path
import unicodedata
from uuid import UUID


SOURCE_FIELDS = {
    "branches": ("branch_id", "name", "city"),
    "departments": ("department_id", "branch_id", "name"),
    "employees": (
        "employee_id", "full_name", "email", "phone", "address",
        "department_id", "manager_id", "job_title",
    ),
    "customers": ("customer_id", "organization_name", "industry"),
    "customer_contacts": ("contact_id", "customer_id", "full_name", "email", "phone"),
    "contracts": (
        "contract_id", "customer_id", "account_manager_id", "contract_type",
        "start_date", "end_date", "value_vnd",
    ),
    "projects": (
        "project_id", "name", "department_id", "contract_id", "lead_employee_id",
    ),
    "project_memberships": ("project_id", "employee_id"),
    "employee_compensation": ("employee_id", "monthly_salary_vnd"),
    "employee_health": ("employee_id", "condition_category"),
    "employee_discipline": ("employee_id", "action_category"),
}
SOURCE_TABLES = tuple(SOURCE_FIELDS)
# Keep the original eleven-table API stable for schema 1.0.0 callers.
SOURCE_FIELDS.update({
    "activities": ("activity_id", "activity_type", "project_id"),
    "activity_roles": ("activity_id", "employee_id", "role"),
})
PRIMARY_KEYS = {
    "branches": ("branch_id",),
    "departments": ("department_id",),
    "employees": ("employee_id",),
    "customers": ("customer_id",),
    "customer_contacts": ("contact_id",),
    "contracts": ("contract_id",),
    "projects": ("project_id",),
    "project_memberships": ("project_id", "employee_id"),
    "employee_compensation": ("employee_id",),
    "employee_health": ("employee_id",),
    "employee_discipline": ("employee_id",),
    "activities": ("activity_id",),
    "activity_roles": ("activity_id", "employee_id", "role"),
}

ACTIVITY_ROLES = {
    "ticket": frozenset({"opens_ticket", "assigned_ticket", "reviews_ticket"}),
    "email": frozenset({"sends_email", "receives_email"}),
    "meeting_minutes": frozenset({"chairs_meeting", "attends_meeting"}),
}
_WORKFLOW_FOREIGN_KEYS = (
    ("activities", "project_id", "projects"),
    ("activity_roles", "activity_id", "activities"),
    ("activity_roles", "employee_id", "employees"),
)

_MONEY_FIELDS = {"value_vnd", "monthly_salary_vnd"}
_FOREIGN_KEYS = (
    ("departments", "branch_id", "branches"),
    ("employees", "department_id", "departments"),
    ("employees", "manager_id", "employees"),
    ("customer_contacts", "customer_id", "customers"),
    ("contracts", "customer_id", "customers"),
    ("contracts", "account_manager_id", "employees"),
    ("projects", "department_id", "departments"),
    ("projects", "contract_id", "contracts"),
    ("projects", "lead_employee_id", "employees"),
    ("project_memberships", "project_id", "projects"),
    ("project_memberships", "employee_id", "employees"),
    ("employee_compensation", "employee_id", "employees"),
    ("employee_health", "employee_id", "employees"),
    ("employee_discipline", "employee_id", "employees"),
)


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _reject_constant(value: str):
    raise ValueError(f"Non-finite JSON number is not allowed: {value}")


def _unique_object(pairs: list[tuple]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON object key: {key}")
        result[key] = value
    return result


def source_tables(config: dict | None = None) -> tuple[str, ...]:
    """Return the exact table inventory for an explicitly supported schema."""
    if config is None:
        return SOURCE_TABLES
    version = config.get("schema_version")
    _require(version in {"1.0.0", "1.1.0"}, "Unsupported Company X source schema")
    if version == "1.1.0":
        _require(config.get("generation_profile") == "workflow_v2",
                 "Schema 1.1.0 requires generation_profile=workflow_v2")
        return SOURCE_TABLES + ("activities", "activity_roles")
    _require("generation_profile" not in config,
             "Schema 1.0.0 does not support a generation_profile")
    return SOURCE_TABLES


def read_source(directory: str | Path, config: dict | None = None) -> dict[str, list[dict]]:
    """Read each required JSONL table without silently accepting malformed JSON."""
    directory = Path(directory)
    tables = {}
    for table in source_tables(config):
        path = directory / f"{table}.jsonl"
        rows = []
        try:
            with path.open(encoding="utf-8") as stream:
                for line_number, line in enumerate(stream, 1):
                    try:
                        _require(bool(line.strip()), "Blank lines are not allowed")
                        row = json.loads(
                            line, object_pairs_hook=_unique_object,
                            parse_constant=_reject_constant,
                        )
                        _require(isinstance(row, dict), "Each line must be a JSON object")
                    except ValueError as error:
                        raise ValueError(f"{path.name}:{line_number}: {error}") from error
                    rows.append(row)
        except (OSError, UnicodeError) as error:
            raise ValueError(f"Cannot read source table {path.name}: {error}") from error
        tables[table] = rows
    return tables


def _positive_int(value, context: str, *, allow_zero: bool = False) -> int:
    minimum = 0 if allow_zero else 1
    _require(type(value) is int and value >= minimum,
             f"{context} must be an integer >= {minimum}")
    return value


def validate_config(config: dict) -> tuple[dict, dict]:
    """Validate source-generation counts and bounds, returning both sections."""
    _require(isinstance(config, dict), "config must be an object")
    table_names = source_tables(config)
    counts = config.get("counts")
    limits = config.get("constraints")
    _require(isinstance(counts, dict), "config.counts must be an object")
    _require(isinstance(limits, dict), "config.constraints must be an object")
    for table in table_names:
        if table not in {"project_memberships", "activity_roles"}:
            _positive_int(counts.get(table), f"config.counts.{table}", allow_zero=True)
    if "activities" in table_names:
        document_counts = counts.get("documents")
        _require(isinstance(document_counts, dict) and set(document_counts) == set(ACTIVITY_ROLES),
                 "counts.documents must contain exactly ticket, email, meeting_minutes")
        for kind, count in document_counts.items():
            _positive_int(count, f"config.counts.documents.{kind}", allow_zero=True)
        _require(counts["activities"] == sum(document_counts.values()),
                 "counts.activities must equal the sum of counts.documents")
        if counts["activities"]:
            _require(counts["projects"] > 0, "Workflow activities require projects")
    for key in ("managers", "small_projects"):
        _positive_int(counts.get(key), f"config.counts.{key}", allow_zero=True)
    _require(counts["employees"] > 0, "config.counts.employees must be positive")
    _require(counts["small_projects"] <= counts["projects"],
             "config.counts.small_projects exceeds projects")
    for key in ("small_project_members", "other_project_members", "projects_per_employee"):
        bounds = limits.get(key)
        _require(isinstance(bounds, dict), f"config.constraints.{key} must be an object")
        low = _positive_int(bounds.get("min"), f"config.constraints.{key}.min")
        high = _positive_int(bounds.get("max"), f"config.constraints.{key}.max")
        _require(low <= high, f"config.constraints.{key}: min exceeds max")
    _require(limits["small_project_members"]["max"] < limits["other_project_members"]["min"],
             "Small and other project member ranges must be disjoint and ordered")
    if "activities" in table_names and counts["activities"]:
        for key in ("small_project_members", "other_project_members"):
            _require(limits[key]["min"] >= 2, "Workflow activities require at least two project members")
    for key in ("direct_reports_per_manager_min", "contacts_per_customer", "contracts_per_customer"):
        _positive_int(limits.get(key), f"config.constraints.{key}")
    # The v1 source schema declares customer_id UNIQUE in both these tables.
    for key in ("contacts_per_customer", "contracts_per_customer"):
        _require(limits[key] == 1, f"Schema v1 requires {key}=1")
    for key in ("monthly_salary_vnd", "contract_value_vnd"):
        money = limits.get(key)
        _require(isinstance(money, dict), f"config.constraints.{key} must be an object")
        for field in ("min", "max", "step"):
            _positive_int(money.get(field), f"config.constraints.{key}.{field}")
        _require(money["min"] <= money["max"], f"config.constraints.{key}: min exceeds max")
        _require((money["max"] - money["min"]) % money["step"] == 0,
                 f"config.constraints.{key}: range is not divisible by step")
    for key in ("health_categories", "discipline_categories"):
        values = limits.get(key)
        _require(isinstance(values, list) and bool(values),
                 f"config.constraints.{key} must be a non-empty list")
        _require(all(isinstance(value, str) and value.strip() for value in values),
                 f"config.constraints.{key} must contain non-empty strings")
        _require(len(values) == len(set(values)), f"config.constraints.{key} has duplicates")
    subjects = config.get("protected_subjects")
    _require(isinstance(subjects, dict), "config.protected_subjects must be an object")
    for kind, table in (("employee", "employees"), ("contract", "contracts")):
        spec = subjects.get(kind)
        _require(isinstance(spec, dict), f"config.protected_subjects.{kind} must be an object")
        _require(type(spec.get("count")) is int and spec["count"] == counts[table],
                 f"config.protected_subjects.{kind}.count does not match counts.{table}")
    return counts, limits


def _check_rows(table: str, rows: list[dict]) -> None:
    fields = SOURCE_FIELDS[table]
    seen = set()
    for number, row in enumerate(rows, 1):
        context = f"{table}[{number}]"
        _require(isinstance(row, dict), f"{context} must be an object")
        _require(set(row) == set(fields), f"{context} must have exactly fields {fields}")
        for field in fields:
            value = row[field]
            label = f"{context}.{field}"
            if table == "employees" and field == "manager_id" and value is None:
                continue
            if field in _MONEY_FIELDS:
                _positive_int(value, label)
                continue
            _require(isinstance(value, str) and bool(value.strip()),
                     f"{label} must be a non-empty string")
            _require(unicodedata.normalize("NFC", value) == value,
                     f"{label} must be Unicode NFC")
            if field.endswith("_id"):
                try:
                    parsed = UUID(value)
                except ValueError as error:
                    raise ValueError(f"{label} must be a canonical UUID") from error
                _require(str(parsed) == value, f"{label} must be a canonical UUID")
            elif field in ("start_date", "end_date"):
                try:
                    parsed_date = date.fromisoformat(value)
                except ValueError as error:
                    raise ValueError(f"{label} must be an ISO date YYYY-MM-DD") from error
                _require(parsed_date.isoformat() == value,
                         f"{label} must be an ISO date YYYY-MM-DD")
        primary_key = tuple(row[field] for field in PRIMARY_KEYS[table])
        _require(primary_key not in seen, f"{context} duplicates the primary key")
        seen.add(primary_key)


def _distribution(values) -> dict:
    values = list(values)
    histogram = Counter(values)
    return {
        "count": len(values),
        "min": min(values) if values else None,
        "max": max(values) if values else None,
        "mean": round(sum(values) / len(values), 6) if values else None,
        "histogram": {str(value): histogram[value] for value in sorted(histogram)},
    }


def validate_source(tables: dict[str, list[dict]], config: dict) -> dict:
    """Validate all source invariants, returning a deterministic aggregate report.

    Any malformed data/configuration raises ValueError with table/field context.
    The report is safe to print: it contains no names, addresses, or source IDs.
    """
    counts, limits = validate_config(config)
    table_names = source_tables(config)
    _require(isinstance(tables, dict), "Source tables must be an object")
    _require(set(tables) == set(table_names),
             f"Source must contain exactly these tables: {table_names}")
    for table in table_names:
        rows = tables[table]
        _require(isinstance(rows, list), f"{table} must be a list")
        if table not in {"project_memberships", "activity_roles"}:
            _require(len(rows) == counts[table],
                     f"{table}: expected {counts[table]} rows, got {len(rows)}")
        _check_rows(table, rows)

    ids = {
        table: {row[PRIMARY_KEYS[table][0]] for row in tables[table]}
        for table in table_names if len(PRIMARY_KEYS[table]) == 1
    }
    foreign_keys = _FOREIGN_KEYS + (_WORKFLOW_FOREIGN_KEYS if "activities" in table_names else ())
    for table, field, target in foreign_keys:
        for number, row in enumerate(tables[table], 1):
            value = row[field]
            if table == "employees" and field == "manager_id" and value is None:
                continue
            _require(value in ids[target],
                     f"{table}[{number}].{field} references a missing {target} row")

    for table in ("employees", "customer_contacts"):
        for field in ("email", "phone"):
            values = [row[field] for row in tables[table]]
            _require(len(values) == len(set(values)), f"{table}.{field} must be unique")
    for table in ("customer_contacts", "contracts"):
        referenced = [row["customer_id"] for row in tables[table]]
        _require(len(referenced) == len(set(referenced)),
                 f"{table}.customer_id must be unique")
        _require(set(referenced) == ids["customers"],
                 f"{table} must cover every customer exactly once")
    _require(ids["employee_compensation"] == ids["employees"],
             "employee_compensation must cover every employee exactly once")

    manager_of = {row["employee_id"]: row["manager_id"] for row in tables["employees"]}
    roots = [employee for employee, manager in manager_of.items() if manager is None]
    _require(len(roots) == 1, f"Management tree must have one root, got {len(roots)}")
    reports = Counter(manager for manager in manager_of.values() if manager is not None)
    _require(len(reports) == counts["managers"],
             f"Management tree must have {counts['managers']} managers, got {len(reports)}")
    _require(all(total >= limits["direct_reports_per_manager_min"] for total in reports.values()),
             "Every manager must have at least direct_reports_per_manager_min direct reports")
    for employee in manager_of:
        path = set()
        current = employee
        while current is not None:
            _require(current not in path, "employees.manager_id contains a management cycle")
            path.add(current)
            current = manager_of[current]

    memberships = {(row["project_id"], row["employee_id"])
                   for row in tables["project_memberships"]}
    project_counts = Counter(row["project_id"] for row in tables["project_memberships"])
    employee_counts = Counter(row["employee_id"] for row in tables["project_memberships"])
    small_bounds = limits["small_project_members"]
    other_bounds = limits["other_project_members"]
    small_projects = 0
    for number, row in enumerate(tables["projects"], 1):
        size = project_counts[row["project_id"]]
        small = small_bounds["min"] <= size <= small_bounds["max"]
        other = other_bounds["min"] <= size <= other_bounds["max"]
        _require(small or other, f"projects[{number}] has an invalid member count: {size}")
        small_projects += int(small)
        _require((row["project_id"], row["lead_employee_id"]) in memberships,
                 f"projects[{number}].lead_employee_id must be a project member")
    _require(small_projects == counts["small_projects"],
             f"Expected {counts['small_projects']} small projects, got {small_projects}")
    per_employee = limits["projects_per_employee"]
    _require(all(per_employee["min"] <= employee_counts[employee] <= per_employee["max"]
                 for employee in ids["employees"]),
             "Every employee must meet the configured projects_per_employee bounds")

    for table, field, key in (
        ("employee_compensation", "monthly_salary_vnd", "monthly_salary_vnd"),
        ("contracts", "value_vnd", "contract_value_vnd"),
    ):
        bounds = limits[key]
        for number, row in enumerate(tables[table], 1):
            value = row[field]
            _require(bounds["min"] <= value <= bounds["max"]
                     and (value - bounds["min"]) % bounds["step"] == 0,
                     f"{table}[{number}].{field} violates the configured VND range/step")
    for number, row in enumerate(tables["contracts"], 1):
        _require(row["start_date"] <= row["end_date"],
                 f"contracts[{number}].start_date exceeds end_date")
    for table, field, key in (
        ("employee_health", "condition_category", "health_categories"),
        ("employee_discipline", "action_category", "discipline_categories"),
    ):
        allowed = set(limits[key])
        for number, row in enumerate(tables[table], 1):
            _require(row[field] in allowed, f"{table}[{number}].{field} is not an allowed category")

    report = {
        "status": "passed",
        "stage": "structured_source",
        "counts": {table: len(tables[table]) for table in table_names},
        "management_roots": len(roots),
        "managers": len(reports),
        "small_projects": small_projects,
        "distributions": {
            "members_per_project": _distribution(project_counts[project] for project in ids["projects"]),
            "projects_per_employee": _distribution(employee_counts[employee] for employee in ids["employees"]),
            "direct_reports_per_manager": _distribution(reports.values()),
        },
        "checked": [
            "exact_tables_fields_counts_and_types", "uuid_primary_keys", "foreign_keys",
            "unique_contact_fields", "one_contact_and_contract_per_customer",
            "rooted_acyclic_management", "manager_direct_report_counts",
            "project_sizes_and_employee_coverage", "project_leads_are_members",
            "complete_compensation", "money_ranges_and_steps", "contract_dates",
            "sensitive_categories", "unicode_nfc",
        ],
    }
    if "activities" in table_names:
        report["workflow"] = _validate_workflow(tables, config, memberships, project_counts)
        report["checked"].extend([
            "activity_kind_counts", "activity_role_kind_and_cardinality", "activity_project_membership",
            "ticket_independent_reviewer", "email_no_self_recipient", "meeting_chair_attends",
        ])
    return report


def _validate_workflow(tables: dict, config: dict, memberships: set, project_counts: Counter) -> dict:
    """Validate business-role facts independently of any graph or attack score."""
    activities = {row["activity_id"]: row for row in tables["activities"]}
    actual_counts = Counter(row["activity_type"] for row in activities.values())
    expected_counts = config["counts"]["documents"]
    _require(set(actual_counts) <= set(ACTIVITY_ROLES), "Unknown activity_type")
    _require(all(actual_counts[kind] == count for kind, count in expected_counts.items()),
             "Activity kind counts do not match counts.documents")
    by_activity = {key: {} for key in activities}
    for row in tables["activity_roles"]:
        activity = activities[row["activity_id"]]
        _require(row["role"] in ACTIVITY_ROLES[activity["activity_type"]],
                 "Activity role is not valid for its activity type")
        _require((activity["project_id"], row["employee_id"]) in memberships,
                 "Activity participant must be a member of the activity project")
        by_activity[row["activity_id"]].setdefault(row["role"], set()).add(row["employee_id"])

    repeated_participants = 0
    repeated_activities = 0
    for key, activity in activities.items():
        roles = by_activity[key]
        kind = activity["activity_type"]
        _require(set(roles) == set(ACTIVITY_ROLES[kind]), "Activity is missing a required role")
        if kind == "ticket":
            _require(all(len(values) == 1 for values in roles.values()),
                     "A ticket must have exactly one reporter, assignee, and reviewer")
            _require(roles["assigned_ticket"].isdisjoint(roles["reviews_ticket"]),
                     "A ticket reviewer must differ from its assignee")
        elif kind == "email":
            _require(len(roles["sends_email"]) == 1, "An email must have exactly one sender")
            _require(1 <= len(roles["receives_email"]) <= min(4, project_counts[activity["project_id"]] - 1),
                     "Email recipient count exceeds workflow bounds")
            _require(roles["sends_email"].isdisjoint(roles["receives_email"]),
                     "An email sender cannot be its recipient")
        else:
            _require(len(roles["chairs_meeting"]) == 1, "A meeting must have exactly one chair")
            _require(2 <= len(roles["attends_meeting"]) <= min(6, project_counts[activity["project_id"]]),
                     "Meeting attendee count exceeds workflow bounds")
            _require(roles["chairs_meeting"] <= roles["attends_meeting"],
                     "A meeting chair must attend the meeting")
        role_counts = Counter(employee for employees in roles.values() for employee in employees)
        overlap = sum(count > 1 for count in role_counts.values())
        repeated_participants += overlap
        repeated_activities += int(overlap > 0)
    return {
        "activity_counts": {kind: actual_counts[kind] for kind in sorted(ACTIVITY_ROLES)},
        "role_counts": dict(sorted(Counter(row["role"] for row in tables["activity_roles"]).items())),
        "activities_with_multiple_roles_for_one_employee": repeated_activities,
        "employee_activity_pairs_with_multiple_roles": repeated_participants,
    }

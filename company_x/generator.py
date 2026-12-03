"""Generate and validate private structured source tables for Company X.

This stage makes no LLM calls and does not publish graphs or identity mappings.
"""
from __future__ import annotations

from datetime import date, timedelta
import hashlib
from importlib.metadata import version
import json
from pathlib import Path
import platform
import random
import unicodedata
from uuid import UUID, uuid5

from .validation import (
    PRIMARY_KEYS, SOURCE_TABLES, read_source, source_tables, validate_config, validate_source,
)

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = Path(__file__).with_name("schema_config.json")
DEFAULT_OUTPUT = ROOT / "data" / "private" / "company_x"
GENERATOR_VERSION = "1.0.0"
NAMESPACE = UUID("ac6c16a6-fb06-4bce-b74a-cea13cbb28ee")
CITIES = ("Hà Nội", "Đà Nẵng", "TP. Hồ Chí Minh")
DEPARTMENTS = (
    ("Ban giám đốc", "Chuyên viên điều hành"),
    ("Nhân sự", "Chuyên viên nhân sự"),
    ("Phát triển phần mềm", "Lập trình viên"),
    ("Hạ tầng", "Kỹ sư hệ thống"),
    ("Kinh doanh", "Chuyên viên kinh doanh"),
    ("Chăm sóc khách hàng", "Chuyên viên hỗ trợ"),
    ("Tài chính", "Kế toán viên"),
    ("Kiểm thử", "Kỹ sư kiểm thử"),
    ("Truyền thông", "Chuyên viên truyền thông"),
    ("Vận hành", "Chuyên viên vận hành"),
)
INDUSTRIES = ("Giáo dục", "Bán lẻ", "Vận tải", "Sản xuất", "Dịch vụ", "Nông nghiệp")
CONTRACT_TYPES = ("Triển khai phần mềm", "Bảo trì", "Tư vấn", "Thuê dịch vụ")
PROJECT_NAMES = (
    "Sao Mai", "Bình Minh", "Hải Đăng", "Mây Xanh", "Sông Hồng", "Hoa Sen",
    "Tre Xanh", "Ánh Dương", "Cầu Vồng", "Đại Dương", "Núi Xanh", "Mùa Xuân",
    "Hạt Mầm", "Cánh Buồm", "Sóng Biển", "Trăng Sáng", "Dòng Chảy", "Gió Mới",
    "Chân Trời", "Vườn Xanh", "Thác Bạc", "Mặt Trời", "Ngọc Lam", "Rừng Xanh",
    "Bến Cảng", "Cánh Chim", "Đồi Chè", "Phù Sa", "Cửa Biển", "Tia Nắng",
)


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _json_bytes(value) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2,
                       allow_nan=False) + "\n").encode("utf-8")


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _read_json(path: Path) -> dict:
    def unique_object(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"Duplicate JSON key: {key}")
            result[key] = value
        return result

    def reject_constant(value):
        raise ValueError(f"Non-finite JSON number: {value}")

    try:
        result = json.loads(path.read_text(encoding="utf-8"),
                            object_pairs_hook=unique_object, parse_constant=reject_constant)
    except (OSError, ValueError, UnicodeError) as error:
        raise ValueError(f"Cannot read JSON file {path.name}: {error}") from error
    _require(isinstance(result, dict), f"{path.name} must contain a JSON object")
    return result


def _seed(config: dict, stream: str) -> int:
    return int.from_bytes(hashlib.sha256(f"{config['seed']}:{stream}".encode()).digest(), "big")


def _rng(config: dict, stream: str) -> random.Random:
    return random.Random(_seed(config, stream))


def _id(config: dict, table: str, index: int) -> str:
    return str(uuid5(NAMESPACE, f"{config['seed']}:{table}:{index}"))


def _text(value: str) -> str:
    return unicodedata.normalize("NFC", " ".join(value.split()))


def _check_generation_config(config: dict) -> None:
    counts, limits = validate_config(config)
    _require(config.get("dataset") == "company_x", "Expected dataset=company_x")
    _require(config.get("schema_version") in ("1.0.0", "1.1.0"), "Unsupported Company X schema version")
    _require(type(config.get("seed")) is int, "seed must be an integer")
    _require(config.get("locale") == "vi_VN", "This generator requires locale=vi_VN")
    try:
        snapshot = date.fromisoformat(config["snapshot_date"])
        _require(snapshot.isoformat() == config["snapshot_date"], "snapshot_date must be YYYY-MM-DD")
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError("snapshot_date must be YYYY-MM-DD") from error
    _require(date.min + timedelta(days=365) <= snapshot <= date.max - timedelta(days=730),
             "snapshot_date must allow contract dates from 365 days before to 730 days after it")
    _require(counts["branches"] == len(CITIES), "v1 branch catalog requires 3 branches")
    _require(counts["departments"] == len(DEPARTMENTS), "v1 department catalog requires 10 departments")
    _require(counts["managers"] == counts["departments"], "v1 requires one manager per department")
    manager_staff = counts["managers"] * limits["direct_reports_per_manager_min"]
    _require(counts["employees"] >= counts["managers"] + manager_staff,
             "Not enough employees to assign staff to each department manager")
    _require(counts["employee_compensation"] == counts["employees"],
             "Every employee requires a compensation row")
    for table in ("employee_health", "employee_discipline"):
        _require(counts[table] <= counts["employees"], f"{table} exceeds employee population")
    _require(counts["customers"] > 0, "At least one customer is required")
    for table in ("customer_contacts", "contracts"):
        _require(counts[table] == counts["customers"], f"v1 requires one {table} row per customer")
    n, p, small = counts["employees"], counts["projects"], counts["small_projects"]
    _require(0 < p <= len(PROJECT_NAMES), "v1 project catalog supports 1 to 30 projects")
    per = limits["projects_per_employee"]
    _require(per["max"] <= p, "projects_per_employee exceeds the number of projects")
    low = high = 0
    for count, key in ((small, "small_project_members"), (p - small, "other_project_members")):
        bounds = limits[key]
        _require(bounds["max"] <= n, "Project size exceeds the employee population")
        low += count * bounds["min"]
        high += count * bounds["max"]
    _require(max(low, n * per["min"]) <= min(high, n * per["max"]),
             "Infeasible project membership capacity for the employee bounds")


def load_config(path: str | Path = DEFAULT_CONFIG) -> dict:
    config = _read_json(Path(path))
    _check_generation_config(config)
    return config


def _memberships(config: dict, employees: list[dict]) -> list[list[str]]:
    """Realize bounded project/employee degrees as a simple bipartite graph."""
    rng = _rng(config, "project_memberships")
    counts, limits = config["counts"], config["constraints"]
    bounds = [limits["small_project_members"] if i < counts["small_projects"]
              else limits["other_project_members"] for i in range(counts["projects"])]
    sizes = [rng.randint(bound["min"], bound["max"]) for bound in bounds]
    low = counts["employees"] * limits["projects_per_employee"]["min"]
    high = counts["employees"] * limits["projects_per_employee"]["max"]
    while sum(sizes) < low:
        i = rng.choice([i for i, bound in enumerate(bounds) if sizes[i] < bound["max"]])
        sizes[i] += 1
    while sum(sizes) > high:
        i = rng.choice([i for i, bound in enumerate(bounds) if sizes[i] > bound["min"]])
        sizes[i] -= 1
    # Balanced employee degrees make project capacity feasible without leaving
    # a few people with zero memberships. Random tie order avoids ordinal bias.
    base, extra = divmod(sum(sizes), len(employees))
    order = list(range(len(employees)))
    rng.shuffle(order)
    degrees = [base] * len(employees)
    for i in order[:extra]:
        degrees[i] += 1
    project_order = list(range(len(sizes)))
    rng.shuffle(project_order)
    project_order.sort(key=lambda i: sizes[i], reverse=True)
    result = [[] for _ in sizes]
    # Bipartite Havel-Hakimi: consume the largest project degree against the
    # largest remaining employee degrees, with seeded tie-breaking.
    for project in project_order:
        rng.shuffle(order)
        order.sort(key=lambda i: degrees[i], reverse=True)
        chosen = order[:sizes[project]]
        _require(all(degrees[i] > 0 for i in chosen), "Cannot realize project memberships")
        for i in chosen:
            result[project].append(employees[i]["employee_id"])
            degrees[i] -= 1
    _require(not any(degrees), "Unassigned project memberships remain")
    return result


def generate_tables(config: dict) -> dict[str, list[dict]]:
    _check_generation_config(config)
    from faker import Faker

    counts, limits = config["counts"], config["constraints"]
    tables = {name: [] for name in source_tables(config)}
    for i, city in enumerate(CITIES):
        tables["branches"].append({"branch_id": _id(config, "branches", i),
                                   "name": f"Chi nhánh {city}", "city": city})
    for i, (name, _) in enumerate(DEPARTMENTS):
        tables["departments"].append({"department_id": _id(config, "departments", i),
                                      "branch_id": tables["branches"][i % 3]["branch_id"], "name": name})

    rng = _rng(config, "organization")
    fake = Faker(config["locale"])
    fake.seed_instance(_seed(config, "employee_pii"))
    employee_ids = [_id(config, "employees", i) for i in range(counts["employees"])]
    department_slots = [i for i in range(counts["departments"])
                        for _ in range(limits["direct_reports_per_manager_min"])]
    remaining = counts["employees"] - counts["managers"] - len(department_slots)
    department_slots.extend(rng.choices(range(10), weights=[1, 3, 6, 5, 4, 3, 2, 2, 1, 1], k=remaining))
    rng.shuffle(department_slots)
    for i, employee_id in enumerate(employee_ids):
        department = i if i < counts["managers"] else department_slots[i - counts["managers"]]
        manager = None if i == 0 else employee_ids[0 if i < counts["managers"] else department]
        title = "Tổng giám đốc" if i == 0 else (
            f"Trưởng {DEPARTMENTS[department][0]}" if i < counts["managers"] else DEPARTMENTS[department][1])
        tables["employees"].append({
            "employee_id": employee_id, "full_name": _text(fake.name()),
            "email": _text(fake.unique.ascii_safe_email()),
            "phone": _text(fake.unique.phone_number()),
            "address": _text(f"{fake.street_address()}, {CITIES[department % 3]}"),
            "department_id": tables["departments"][department]["department_id"],
            "manager_id": manager, "job_title": title,
        })

    fake = Faker(config["locale"])
    fake.seed_instance(_seed(config, "customer_pii"))
    rng = _rng(config, "customers")
    used_emails = {row["email"] for row in tables["employees"]}
    used_phones = {row["phone"] for row in tables["employees"]}

    def unique_contact(provider, used: set[str]) -> str:
        for _ in range(10000):
            value = _text(provider())
            if value not in used:
                used.add(value)
                return value
        raise ValueError("Could not generate a unique contact field")

    for i in range(counts["customers"]):
        customer_id = _id(config, "customers", i)
        tables["customers"].append({"customer_id": customer_id,
                                    "organization_name": _text(fake.company()),
                                    "industry": rng.choice(INDUSTRIES)})
        tables["customer_contacts"].append({
            "contact_id": _id(config, "customer_contacts", i), "customer_id": customer_id,
            "full_name": _text(fake.name()),
            "email": unique_contact(fake.ascii_safe_email, used_emails),
            "phone": unique_contact(fake.phone_number, used_phones),
        })

    def money(rng: random.Random, name: str) -> int:
        rule = limits[name]
        return rng.randrange(rule["min"], rule["max"] + 1, rule["step"])

    rng = _rng(config, "contracts")
    snapshot = date.fromisoformat(config["snapshot_date"])
    for i, customer in enumerate(tables["customers"]):
        start = snapshot - timedelta(days=rng.randint(1, 365))
        tables["contracts"].append({
            "contract_id": _id(config, "contracts", i), "customer_id": customer["customer_id"],
            "account_manager_id": rng.choice(employee_ids[:counts["managers"]]),
            "contract_type": rng.choice(CONTRACT_TYPES), "start_date": start.isoformat(),
            "end_date": (snapshot + timedelta(days=rng.randint(30, 730))).isoformat(),
            "value_vnd": money(rng, "contract_value_vnd"),
        })

    assignments = _memberships(config, tables["employees"])
    employee_by_id = {row["employee_id"]: row for row in tables["employees"]}
    rng = _rng(config, "projects")
    for i, members in enumerate(assignments):
        project_id = _id(config, "projects", i)
        lead = rng.choice(members)
        tables["projects"].append({
            "project_id": project_id, "name": f"Dự án {PROJECT_NAMES[i]}",
            "department_id": employee_by_id[lead]["department_id"],
            "contract_id": rng.choice(tables["contracts"])["contract_id"], "lead_employee_id": lead,
        })
        tables["project_memberships"].extend({"project_id": project_id, "employee_id": employee}
                                              for employee in members)

    rng = _rng(config, "employee_compensation")
    tables["employee_compensation"] = [
        {"employee_id": employee, "monthly_salary_vnd": money(rng, "monthly_salary_vnd")}
        for employee in employee_ids
    ]
    for table, field, category_key in (
        ("employee_health", "condition_category", "health_categories"),
        ("employee_discipline", "action_category", "discipline_categories"),
    ):
        rng = _rng(config, table)
        tables[table] = [{"employee_id": employee, field: rng.choice(limits[category_key])}
                         for employee in rng.sample(employee_ids, counts[table])]
    if config["schema_version"] == "1.1.0":
        from .workflow import populate_workflow
        populate_workflow(tables, config)
    for table, rows in tables.items():
        rows.sort(key=lambda row: tuple(row[key] for key in PRIMARY_KEYS[table]))
    validate_source(tables, config)
    return tables


def _payload(config: dict, tables: dict) -> tuple[dict, dict[str, bytes]]:
    payload = {"source_config.json": _json_bytes(config),
               "validation_report.json": _json_bytes(validate_source(tables, config))}
    files = {}
    for table in source_tables(config):
        relative = f"source/{table}.jsonl"
        raw = b"".join((json.dumps(row, ensure_ascii=False, sort_keys=True, allow_nan=False)
                        + "\n").encode("utf-8") for row in tables[table])
        payload[relative] = raw
        files[table] = {"path": relative, "rows": len(tables[table]), "sha256": _sha(raw)}
    manifest = {
        "dataset": "company_x", "synthetic": True, "schema_version": config["schema_version"],
        "seed": config["seed"], "locale": config["locale"], "snapshot_date": config["snapshot_date"],
        "generator": {
            "version": "1.1.0" if config["schema_version"] == "1.1.0" else GENERATOR_VERSION,
            "python_version": platform.python_version(),
            "dependencies": {"Faker": version("Faker"), "tzdata": version("tzdata")},
            "code_sha256": {name: _sha(Path(__file__).with_name(name).read_bytes())
                            for name in (("generator.py", "validation.py", "workflow.py")
                                         if config["schema_version"] == "1.1.0"
                                         else ("generator.py", "validation.py"))},
        },
        "config": {"path": "source_config.json", "sha256": _sha(payload["source_config.json"])},
        "validation": {"path": "validation_report.json", "sha256": _sha(payload["validation_report.json"])},
        "files": files,
        "stages": {"structured_source": "complete", "documents": "pending", "two_key_graph": "pending",
                   "move_corpora": "pending", "attacks": "pending", "demo_export": "pending"},
    }
    if config["schema_version"] == "1.1.0":
        manifest["stages"]["structured_workflow"] = "complete"
    return manifest, payload


def verify_source(output_root: str | Path = DEFAULT_OUTPUT) -> dict:
    root = Path(output_root)
    manifest = _read_json(root / "manifest.json")
    _require(manifest.get("dataset") == "company_x" and manifest.get("synthetic") is True,
             "Not a synthetic Company X source manifest")
    config = load_config(root / "source_config.json")
    required_tables = source_tables(config)
    files = manifest.get("files")
    _require(isinstance(files, dict) and set(files) == set(required_tables),
             "Manifest must list exactly the source tables required by its schema")
    entries = [(files[name], f"source/{name}.jsonl") for name in required_tables]
    entries += [(manifest.get("config"), "source_config.json"),
                (manifest.get("validation"), "validation_report.json")]
    for entry, expected in entries:
        _require(isinstance(entry, dict) and entry.get("path") == expected,
                 f"Manifest path must be {expected}")
        try:
            actual = _sha((root / expected).read_bytes())
        except OSError as error:
            raise ValueError(f"Cannot read {expected}: {error}") from error
        _require(actual == entry.get("sha256"), f"Checksum mismatch: {expected}; source may have been edited")
    for key in ("schema_version", "seed", "locale", "snapshot_date"):
        _require(manifest.get(key) == config[key], f"Manifest {key} does not match source config")
    tables = read_source(root / "source", config)
    for name, rows in tables.items():
        _require(type(files[name].get("rows")) is int and files[name]["rows"] == len(rows),
                 f"Manifest row count does not match {name}")
    report = validate_source(tables, config)
    _require(_read_json(root / "validation_report.json") == report,
             "Stored validation report does not match the actual source")
    return report


def generate_source(config_path: str | Path = DEFAULT_CONFIG,
                    output_root: str | Path = DEFAULT_OUTPUT) -> dict:
    root = Path(output_root).resolve()
    _require(not root.is_relative_to((ROOT / "data" / "demo").resolve()),
             "Private source must not be written into data/demo")
    config = load_config(config_path)
    if root.exists() and any(root.iterdir()):
        # Never silently replace source edited by the user or invalidate caches
        # after changing seed/config/generator. Use a new output directory.
        verify_source(root)
        existing = _read_json(root / "manifest.json")
    else:
        existing = None
    tables = generate_tables(config)
    manifest, payload = _payload(config, tables)
    if existing is not None:
        _require(existing == manifest,
                 "Existing source belongs to different config/code/runtime; use a new --output directory")
        return existing
    root.mkdir(parents=True, exist_ok=True)
    (root / "source").mkdir(exist_ok=True)
    for relative, raw in payload.items():
        with (root / relative).open("xb") as stream:
            stream.write(raw)
    # Written last: an interrupted export cannot masquerade as a completed run.
    with (root / "manifest.json").open("xb") as stream:
        stream.write(_json_bytes(manifest))
    verify_source(root)
    return manifest

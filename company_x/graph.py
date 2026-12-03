"""Build and independently verify the Company X two-key release (corpus 00)."""
from __future__ import annotations

from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import unicodedata

from .generator import DEFAULT_OUTPUT, ROOT, load_config, verify_source
from .projection import check_projection_config, project_tables
from .validation import read_source, validate_source

DEFAULT_DEMO = ROOT / "data" / "demo" / "company_x"
GRAPH_VERSION = "1.0.0"
SOURCE_TYPES = {
    "employee": ("employees", "employee_id"),
    "contract": ("contracts", "contract_id"),
    "contact": ("customer_contacts", "contact_id"),
    "customer": ("customers", "customer_id"),
    "department": ("departments", "department_id"),
    "branch": ("branches", "branch_id"),
    "project": ("projects", "project_id"),
}
VALUE_TYPES = {"job_title", "contract_type", "industry", "money", "health_category", "discipline_category"}
PRIVATE_FILES = ("vault/release_aliases.jsonl", "evaluation/answer_keys.jsonl")
PUBLIC_FILES = (
    "corpora/00/triples.tsv", "corpora/00/entities.jsonl", "corpora/00/subjects.json",
    "corpora/00/candidates.json", "corpora/00/summary.json", "privacy_report.json",
)


def _require(condition, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _json(value) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2,
                       allow_nan=False) + "\n").encode("utf-8")


def _jsonl(rows: list[dict]) -> bytes:
    return b"".join((json.dumps(row, ensure_ascii=False, sort_keys=True, allow_nan=False)
                     + "\n").encode("utf-8") for row in rows)


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        _require(key not in result, f"Duplicate JSON field: {key}")
        result[key] = value
    return result


def _reject_constant(value):
    raise ValueError(f"Invalid JSON number: {value}")


def _decode(raw: bytes):
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object,
                          parse_constant=_reject_constant)
    except (ValueError, UnicodeError) as error:
        raise ValueError(f"Invalid graph JSON: {error}") from error


def _read(path: Path) -> bytes:
    try:
        return path.read_bytes()
    except OSError as error:
        raise ValueError(f"Cannot read {path.name}: {error}") from error


def _rows(raw: bytes) -> list[dict]:
    return [_decode(line) for line in raw.splitlines()]


def _forbidden_values(tables: dict) -> set[str]:
    values = {value for rows in tables.values() for row in rows
              for field, value in row.items() if field.endswith("_id") and isinstance(value, str)}
    for table in ("employees", "customer_contacts"):
        for row in tables[table]:
            values.update(row[field] for field in ("full_name", "email", "phone", "address") if field in row)
    values.update(row["organization_name"] for row in tables["customers"])
    return {unicodedata.normalize("NFC", value).casefold() for value in values}


def _privacy_scan(raw: bytes, tables: dict) -> None:
    text = unicodedata.normalize("NFC", raw.decode("utf-8")).casefold()
    # Inspect decoded JSON strings as well, so escaping a quote or backslash
    # cannot hide a source name embedded in a permitted anchor label.
    if raw.lstrip().startswith((b"{", b"[")):
        try:
            decoded = _decode(raw)
        except ValueError:
            decoded = [_decode(line) for line in raw.splitlines()]

        def strings(value):
            if isinstance(value, str):
                yield value
            elif isinstance(value, list):
                for item in value:
                    yield from strings(item)
            elif isinstance(value, dict):
                for key, item in value.items():
                    yield key
                    yield from strings(item)

        text += "\n" + unicodedata.normalize("NFC", "\n".join(strings(decoded))).casefold()
    # Deliberately omit the matched value from errors: validation logs must not
    # copy personal fields into a public report or user-facing error message.
    _require(not any(value in text for value in _forbidden_values(tables)),
             "Privacy check failed: source identifier or identity text found in the public release")
    _require(not re.search(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", text),
             "Privacy check failed: source UUID-shaped value in the public release")


def validate_graph(graph: dict, tables: dict, config: dict) -> dict:
    """Check the release against relational truth without trusting its builder."""
    validate_source(tables, config)
    check_projection_config(config)
    source_types = dict(SOURCE_TYPES)
    if config["schema_version"] == "1.1.0":
        source_types["activity"] = ("activities", "activity_id")
    _require(isinstance(graph, dict) and set(graph) == {
        "triples", "entities", "subjects", "candidates", "private_aliases", "answer_keys"
    }, "Unexpected graph fields")
    for key in ("triples", "entities", "subjects", "private_aliases", "answer_keys"):
        _require(isinstance(graph[key], list), f"Graph {key} must be a list")
    entities = {}
    tokens = set()
    for row in graph["entities"]:
        _require(isinstance(row, dict) and set(row) == {"id", "type", "key_role", "label"},
                 "Invalid entity fields")
        _require(all(isinstance(value, str) and value for value in row.values()), "Empty entity value")
        _require(row["type"] in set(source_types) | VALUE_TYPES, "Unknown entity type")
        _require(row["key_role"] in {"identified", "masked", "value"}, "Unknown entity key role")
        _require(row["id"] not in entities, "Duplicate entity ID")
        match = re.fullmatch(r"[A-Z][A-Z0-9_]*_([0-9A-F]{16})", row["id"])
        _require(match is not None, "Entity key must be an opaque 16-hex alias")
        _require(match[1] not in tokens, "Repeated alias suffix can link or merge node identities")
        tokens.add(match[1])
        _require(not any(c in row["label"] for c in "\t\n\r"), "Entity label contains a delimiter")
        _require(unicodedata.normalize("NFC", row["label"]) == row["label"], "Entity labels must be NFC")
        entities[row["id"]] = row

    expected_source = {(kind, row[key]): row for kind, (table, key) in source_types.items()
                       for row in tables[table]}
    aliases = {}
    used_aliases = set()
    for row in graph["private_aliases"]:
        _require(isinstance(row, dict) and set(row) == {"entity_type", "source_id", "identified_key"},
                 "Invalid private alias fields")
        _require(all(isinstance(value, str) for value in row.values()), "Invalid private alias values")
        source = (row["entity_type"], row["source_id"])
        alias = row["identified_key"]
        _require(source in expected_source and source not in aliases, "Missing or duplicate alias source")
        _require(alias in entities and alias not in used_aliases, "Source aliases are not bijective")
        entity = entities[alias]
        _require(entity["type"] == source[0] and entity["key_role"] == "identified", "Wrong source node type/role")
        prefix = (config["protected_subjects"][source[0]]["identified_prefix"]
                  if source[0] in config["protected_subjects"] else config["other_entity_prefixes"][source[0]])
        _require(re.fullmatch(re.escape(prefix) + r"[0-9A-F]{16}", alias) is not None, "Wrong identified alias prefix")
        allowed = {alias}
        if source[0] in {"department", "branch", "project"}:
            allowed.add(expected_source[source]["name"])
        _require(entity["label"] in allowed, "Unexpected or identifying source-node label")
        aliases[source] = alias
        used_aliases.add(alias)
    _require(set(aliases) == set(expected_source), "The node registry omits a source entity")

    expected_identified = {alias for (kind, _), alias in aliases.items() if kind in {"employee", "contract"}}
    masked = {}
    for row in graph["answer_keys"]:
        _require(isinstance(row, dict) and set(row) == {"subject_type", "masked_key", "identified_key"},
                 "Invalid private answer key fields")
        kind, mask, identified = row["subject_type"], row["masked_key"], row["identified_key"]
        _require(all(isinstance(value, str) for value in (kind, mask, identified)), "Invalid answer key values")
        _require(kind in {"employee", "contract"} and identified in expected_identified,
                 "Answer key points outside the candidate registry")
        _require(identified not in masked and mask in entities and mask not in masked.values(),
                 "Answer key is not bijective")
        _require(entities[identified]["type"] == kind and entities[mask]["type"] == kind,
                 "Answer key crosses subject types")
        _require(entities[mask]["key_role"] == "masked" and entities[mask]["label"] == mask,
                 "Masked node has identifying metadata")
        _require(re.fullmatch(re.escape(config["protected_subjects"][kind]["masked_prefix"])
                             + r"[0-9A-F]{16}", mask) is not None, "Wrong masked prefix")
        masked[identified] = mask
    _require(set(masked) == expected_identified, "Answer keys do not cover every protected subject")
    expected_subjects = {(entities[key]["type"], mask) for key, mask in masked.items()}
    for row in graph["subjects"]:
        _require(isinstance(row, dict) and set(row) == {"subject_type", "masked_key"}, "Invalid public subject fields")
        _require(all(isinstance(value, str) for value in row.values()), "Invalid public subject values")
    actual_subjects = [(row["subject_type"], row["masked_key"]) for row in graph["subjects"]]
    _require(len(actual_subjects) == len(expected_subjects) and set(actual_subjects) == expected_subjects,
             "Public subjects do not match the complete masked registry")
    candidates = graph["candidates"]
    _require(isinstance(candidates, dict) and set(candidates) == {"employee", "contract"}, "Invalid candidate pools")
    for kind, pool in candidates.items():
        _require(isinstance(pool, list) and all(isinstance(key, str) for key in pool), "Invalid candidate list")
        expected = {alias for (source_type, _), alias in aliases.items() if source_type == kind}
        _require(len(pool) == len(expected) and set(pool) == expected, "Candidate registry omits or mixes subjects")

    values = {}
    for key, row in entities.items():
        if row["key_role"] == "value":
            identity = (row["type"], row["label"])
            _require(row["type"] in VALUE_TYPES and identity not in values, "Typed values were duplicated or mistyped")
            _require(re.fullmatch(r"VAL_[0-9A-F]{16}", key) is not None, "Unexpected typed-value alias")
            values[identity] = key
        else:
            _require(key in used_aliases or key in masked.values(), "Unexpected identified or masked node")

    expected_triples = []
    used_values = set()

    def src(kind, source_id):
        return aliases[kind, source_id]

    def val(kind, label):
        identity = (kind, label)
        _require(identity in values, "Missing typed attribute value")
        used_values.add(identity)
        return values[identity]

    def add(head, predicate, tail):
        expected_triples.append((head, predicate, tail))

    departments = {row["department_id"]: row for row in tables["departments"]}
    for row in tables["employees"]:
        head = src("employee", row["employee_id"])
        add(head, "member_of_department", src("department", row["department_id"]))
        add(head, "works_at_branch", src("branch", departments[row["department_id"]]["branch_id"]))
        if row["manager_id"] is not None:
            add(head, "reports_to", src("employee", row["manager_id"]))
        add(head, "has_job_title", val("job_title", row["job_title"]))
    for row in tables["project_memberships"]:
        add(src("employee", row["employee_id"]), "works_on_project", src("project", row["project_id"]))
    for row in tables["departments"]:
        add(src("department", row["department_id"]), "department_at_branch", src("branch", row["branch_id"]))
    for row in tables["projects"]:
        project = src("project", row["project_id"])
        add(src("employee", row["lead_employee_id"]), "leads_project", project)
        add(project, "project_in_department", src("department", row["department_id"]))
        add(project, "project_under_contract", src("contract", row["contract_id"]))
    for row in tables["contracts"]:
        contract = src("contract", row["contract_id"])
        add(contract, "contract_for_customer", src("customer", row["customer_id"]))
        add(contract, "managed_by_employee", src("employee", row["account_manager_id"]))
        add(contract, "has_contract_type", val("contract_type", row["contract_type"]))
        add(masked[contract], "contract_value", val("money", f"Money:VND:{row['value_vnd']}"))
    for row in tables["customer_contacts"]:
        add(src("contact", row["contact_id"]), "contact_for_customer", src("customer", row["customer_id"]))
    for row in tables["customers"]:
        add(src("customer", row["customer_id"]), "customer_in_industry", val("industry", row["industry"]))
    for row in tables.get("activities", []):
        add(src("activity", row["activity_id"]), "activity_in_project", src("project", row["project_id"]))
    for row in tables.get("activity_roles", []):
        add(src("employee", row["employee_id"]), row["role"], src("activity", row["activity_id"]))
    for table, predicate, field, kind, prefix in (
        ("employee_compensation", "monthly_salary", "monthly_salary_vnd", "money", "Money:VND:"),
        ("employee_health", "health_condition", "condition_category", "health_category", "HealthCategory:"),
        ("employee_discipline", "disciplinary_action", "action_category", "discipline_category", "DisciplineCategory:"),
    ):
        for row in tables[table]:
            add(masked[src("employee", row["employee_id"])], predicate, val(kind, prefix + str(row[field])))
    actual = []
    for triple in graph["triples"]:
        _require(isinstance(triple, (tuple, list)) and len(triple) == 3
                 and all(isinstance(value, str) and value for value in triple), "Invalid triple")
        head, relation, tail = triple
        _require(head in entities and tail in entities, "Triple refers to an unregistered node")
        actual.append(tuple(triple))
    _require(len(actual) == len(set(actual)), "Duplicate release triple")
    _require(set(actual) == set(expected_triples) and len(actual) == len(expected_triples),
             "Release triples do not match source facts and two-key routing")
    _require(set(values) == used_values, "Unreferenced or unexpected value nodes")
    public = {key: graph[key] for key in ("triples", "entities", "subjects", "candidates")}
    _privacy_scan(_json(public), tables)
    return {
        "status": "passed", "dataset": "company_x", "corpus": "00",
        "nodes": len(entities), "triples": len(actual),
        "subjects": {kind: len(candidates[kind]) for kind in sorted(candidates)},
        "candidate_counts": {kind: len(candidates[kind]) for kind in sorted(candidates)},
        "relation_counts": dict(sorted(Counter(row[1] for row in actual).items())),
        "moved_triples": 0,
        "checks": ["source_fact_equivalence", "two_key_routing", "complete_candidate_registry",
                   "bijective_private_mapping", "shared_typed_values", "public_field_allowlist", "no_source_pii_or_ids"],
    }


def _paths(source_root, demo_root) -> tuple[Path, Path]:
    source, demo = Path(source_root).resolve(), Path(demo_root).resolve()
    _require(source.is_dir(), "Source directory does not exist")
    _require(not demo.exists() or demo.is_dir(), "Demo output must be a directory")
    _require(not source.is_relative_to(demo) and not demo.is_relative_to(source),
             "Source/private and demo directories must be separate and must not contain each other")
    _require(not source.is_relative_to((ROOT / "data" / "demo").resolve()), "Private source cannot be in data/demo")
    _require(not demo.is_relative_to((ROOT / "data" / "private").resolve()), "Demo output cannot be in data/private")
    return source, demo


def _load_source(source: Path) -> tuple[dict, dict]:
    verify_source(source)
    config = load_config(source / "source_config.json")
    return read_source(source / "source", config), config


def _safe_file(root: Path, relative: str) -> Path:
    path = root / relative
    _require(path.resolve().is_relative_to(root), f"Managed path escapes its output directory: {relative}")
    return path


def _payload(source: Path, graph: dict, tables: dict, config: dict) -> tuple[dict, dict, dict, dict]:
    report = validate_graph(graph, tables, config)
    summary = {key: report[key] for key in ("dataset", "corpus", "nodes", "triples", "subjects",
                                           "candidate_counts", "relation_counts", "moved_triples")}
    summary.update({"attacks": "pending", "llm_agent": "pending"})
    public = {
        "corpora/00/triples.tsv": "".join("\t".join(row) + "\n" for row in graph["triples"]).encode("utf-8"),
        "corpora/00/entities.jsonl": _jsonl(graph["entities"]),
        "corpora/00/subjects.json": _json(graph["subjects"]),
        "corpora/00/candidates.json": _json(graph["candidates"]),
        "corpora/00/summary.json": _json(summary), "privacy_report.json": _json(report),
    }
    release_id = "cx_" + _sha(public["corpora/00/triples.tsv"] + public["corpora/00/entities.jsonl"])[:24]
    public_manifest = {
        "dataset": "company_x", "synthetic": True, "schema_version": config["schema_version"],
        "graph_version": GRAPH_VERSION, "release_id": release_id, "answer_key_included": False,
        "corpora": {"00": summary},
        "files": {name: {"sha256": _sha(raw)} for name, raw in sorted(public.items())},
        "stages": {"two_key_graph": "complete", "base_corpus_export": "complete",
                   "move_corpora": "pending", "attacks": "pending"},
    }
    public["manifest.json"] = _json(public_manifest)
    for raw in public.values():
        _privacy_scan(raw, tables)
    private = {PRIVATE_FILES[0]: _jsonl(graph["private_aliases"]),
               PRIVATE_FILES[1]: _jsonl(graph["answer_keys"])}
    private_manifest = {
        "dataset": "company_x", "graph_version": GRAPH_VERSION, "release_id": release_id,
        "seed": config["seed"], "source_manifest_sha256": _sha(_read(source / "manifest.json")),
        "source_config_sha256": _sha(_read(source / "source_config.json")),
        "demo_manifest_sha256": _sha(public["manifest.json"]),
        "code_sha256": {name: _sha(Path(__file__).with_name(name).read_bytes())
                        for name in ("projection.py", "graph.py")},
        "private_files": {name: {"sha256": _sha(raw)} for name, raw in sorted(private.items())},
        "stages": public_manifest["stages"],
    }
    private["graph_manifest.json"] = _json(private_manifest)
    return public_manifest, private_manifest, public, private


def _public_inventory(demo: Path) -> set[str]:
    return {path.relative_to(demo).as_posix() for path in demo.rglob("*") if path.is_file()}


def _extension_paths() -> tuple[set[str], set[str]]:
    # Fixed allowlists: a manifest cannot authorize arbitrary extra public data.
    from .corpora import PUBLIC_EXTRA_FILES
    from .attacks import PUBLIC_ATTACK_FILES
    return PUBLIC_EXTRA_FILES, PUBLIC_ATTACK_FILES


def build_graph(source_root: str | Path = DEFAULT_OUTPUT, demo_root: str | Path = DEFAULT_DEMO) -> dict:
    source, demo = _paths(source_root, demo_root)
    if (source / "graph_manifest.json").exists() and (demo / "manifest.json").exists():
        verify_graph(source, demo)
        return _decode(_read(demo / "manifest.json"))
    tables, config = _load_source(source)
    graph = project_tables(tables, config)
    manifest, _, public, private = _payload(source, graph, tables, config)
    if (source / "graph_manifest.json").exists():
        if (demo / "manifest.json").exists():
            verify_graph(source, demo)
        else:
            _require(not _public_inventory(demo), "Existing demo files have no completion manifest")
    _require(_public_inventory(demo) <= set(public), "Demo directory has unexpected files; use a separate demo directory")
    # Preflight every managed file before writing any of them. Source files,
    # mappings, edited releases, and an unrelated FB15k export are not overwritten.
    for root, files in ((source, private), (demo, public)):
        for relative, raw in files.items():
            path = _safe_file(root, relative)
            if path.exists():
                _require(path.is_file() and _read(path) == raw,
                         f"Existing {relative} differs; preserve it and use a separate source/demo release")
    # Both completion manifests are written last within their respective bundles.
    for root, files in ((demo, public), (source, private)):
        for relative, raw in files.items():
            path = _safe_file(root, relative)
            if not path.exists():
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open("xb") as stream:
                    stream.write(raw)
    verify_graph(source, demo)
    return manifest


def verify_graph(source_root: str | Path = DEFAULT_OUTPUT, demo_root: str | Path = DEFAULT_DEMO,
                 *, include_extensions: bool = True) -> dict:
    source, demo = _paths(source_root, demo_root)
    tables, config = _load_source(source)
    manifest_raw = _read(_safe_file(demo, "manifest.json"))
    manifest = _decode(manifest_raw)
    private = _decode(_read(_safe_file(source, "graph_manifest.json")))
    _require(isinstance(manifest, dict) and isinstance(private, dict), "Invalid graph manifest")
    _require(manifest.get("dataset") == "company_x" and manifest.get("answer_key_included") is False,
             "Invalid public graph manifest")
    _require(set(manifest) == {"dataset", "synthetic", "schema_version", "graph_version", "release_id",
                              "answer_key_included", "corpora", "files", "stages"},
             "Unexpected public manifest metadata")
    _require(manifest.get("synthetic") is True and manifest.get("schema_version") == config["schema_version"]
             and manifest.get("graph_version") == GRAPH_VERSION, "Incompatible graph manifest version")
    _require(manifest.get("stages") == {"two_key_graph": "complete", "base_corpus_export": "complete",
                                        "move_corpora": "pending", "attacks": "pending"},
             "Invalid graph stage metadata")
    _require(private.get("source_manifest_sha256") == _sha(_read(source / "manifest.json"))
             and private.get("source_config_sha256") == _sha(_read(source / "source_config.json")),
             "Graph belongs to a different source dataset/config")
    _require(private.get("demo_manifest_sha256") == _sha(manifest_raw), "Demo manifest checksum mismatch")
    _require(private.get("release_id") == manifest.get("release_id"), "Graph release IDs do not match")
    base_files = set(PUBLIC_FILES) | {"manifest.json"}
    move_files, attack_files = _extension_paths()
    inventory = _public_inventory(demo)
    _require(base_files <= inventory and inventory <= base_files | move_files | attack_files,
             "Unexpected or missing demo files")
    public_files, private_files = manifest.get("files"), private.get("private_files")
    _require(isinstance(public_files, dict) and set(public_files) == set(PUBLIC_FILES), "Invalid public file manifest")
    _require(isinstance(private_files, dict) and set(private_files) == set(PRIVATE_FILES), "Invalid private file manifest")
    public_raw, private_raw = {}, {}
    for root, files, output in ((demo, public_files, public_raw), (source, private_files, private_raw)):
        for relative, info in files.items():
            raw = _read(_safe_file(root, relative))
            _require(isinstance(info, dict) and set(info) == {"sha256"} and info.get("sha256") == _sha(raw),
                     f"Checksum mismatch or unexpected metadata: {relative}")
            output[relative] = raw
    triples = []
    for line in public_raw["corpora/00/triples.tsv"].decode("utf-8").splitlines():
        fields = line.split("\t")
        _require(len(fields) == 3, "Malformed TSV triple")
        triples.append(tuple(fields))
    graph = {"triples": triples, "entities": _rows(public_raw["corpora/00/entities.jsonl"]),
             "subjects": _decode(public_raw["corpora/00/subjects.json"]),
             "candidates": _decode(public_raw["corpora/00/candidates.json"]),
             "private_aliases": _rows(private_raw[PRIVATE_FILES[0]]), "answer_keys": _rows(private_raw[PRIVATE_FILES[1]])}
    report = validate_graph(graph, tables, config)
    _require(_decode(public_raw["privacy_report.json"]) == report, "Stored graph validation report does not match actual data")
    summary = _decode(public_raw["corpora/00/summary.json"])
    _require(isinstance(summary, dict), "Invalid corpus summary")
    expected_summary = {key: report[key] for key in ("dataset", "corpus", "nodes", "triples", "subjects",
                                                    "candidate_counts", "relation_counts", "moved_triples")}
    expected_summary.update({"attacks": "pending", "llm_agent": "pending"})
    _require(summary == expected_summary and manifest.get("corpora") == {"00": summary}, "Summary does not match release data")
    expected_release = "cx_" + _sha(public_raw["corpora/00/triples.tsv"] + public_raw["corpora/00/entities.jsonl"])[:24]
    _require(manifest.get("release_id") == expected_release, "Release ID does not match graph content")
    for raw in [manifest_raw, *public_raw.values()]:
        _privacy_scan(raw, tables)
    if include_extensions:
        extensions = {}
        if inventory & move_files or inventory & attack_files:
            from .corpora import verify_corpora
            extensions["move_corpora"] = verify_corpora(source, demo, verify_base=False)
        if inventory & attack_files:
            from .attacks import verify_attacks
            extensions["attacks"] = verify_attacks(source, demo, verify_inputs=False)
        if extensions:
            report = {**report, "extensions": extensions}
    return report

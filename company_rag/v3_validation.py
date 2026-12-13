"""Offline validation of the generated simulated-company v3 dataset."""
from __future__ import annotations

from collections import Counter, defaultdict, deque
import json
from pathlib import Path
import re
from statistics import median

from .v3_graphs import identity_rows
from .v3_source import ordinary_facts, sensitive_facts

from .v3_dataset import (
    EXPOSURE_LEVELS, REGULAR_RELATIONS, RELEASE_LEVELS, SENSITIVE_RELATIONS,
    build_artifacts, json_bytes, read_dataset,
)


HIERARCHY_RELATIONS = frozenset({
    "commune_in_province", "team_in_department", "department_in_branch", "branch_in_organization",
    "skill_in_group", "project_for_client",
})
PUBLIC_RELATIONS = frozenset({
    "works_at_company", "has_job_title", "works_in_city", "has_skill", "graduated_from",
    "graduated_year", "joined_year", "belongs_to_department", "leads_project", "works_on_project",
    "hometown", "born_in",
})
NODE_FIELDS = {"id", "label", "type", "key_role"}
SENSITIVE_FIELDS = {
    "has_medical_condition": "medical_condition", "receives_treatment": "treatment",
    "has_disability_status": "disability_status", "salary_band": "salary_band",
}


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _graph_sets(graph: dict, permitted: frozenset[str], description: str) -> tuple[dict, set[tuple]]:
    require(graph.keys() == {"nodes", "triples"}, f"Cấu trúc đồ thị sai ({description}).")
    require(all(set(node) == NODE_FIELDS and all(isinstance(value, str) and value for value in node.values())
                for node in graph["nodes"]), f"Thuộc tính node sai ({description}).")
    nodes = {node["id"]: node for node in graph["nodes"]}
    require(len(nodes) == len(graph["nodes"]), f"Node trùng ID ({description}).")
    triples = {tuple(triple) for triple in graph["triples"]}
    require(len(triples) == len(graph["triples"]), f"Triple trùng ({description}).")
    require(all(len(triple) == 3 and triple[0] in nodes and triple[2] in nodes and triple[1] in permitted
                for triple in triples), f"Triple sai quan hệ hoặc có đầu mút bị thiếu ({description}).")
    return nodes, triples


def _validate_release(artifacts: dict, source: dict, aliases: dict) -> tuple[dict, dict, set]:
    plan = artifacts["plan.json"]["release"]
    levels, errors = plan["levels"], plan["label_errors"]
    require(set(levels) == set(RELEASE_LEVELS[:4]) and set(errors) == set(RELEASE_LEVELS[4:]),
            "Danh mục bản phát hành v3.1 không hợp lệ.")
    require(not levels["L0"] and all(relation in REGULAR_RELATIONS for group in levels.values() for relation in group),
            "R(L0) phải chỉ có fact nhạy cảm và cạnh phân cấp.")
    journal = [{"corpus": corpus, "base_level": "L2", "relation": relation}
               for corpus, relation in sorted(errors.items())]
    require(artifacts["evaluation/label_errors.json"] == journal,
            "V3 · Nhật ký lỗi gán nhãn không khớp kế hoạch.")
    sensitive = {(aliases[head], relation, tail) for employee in source["employees"]
                 for head, relation, tail in sensitive_facts(employee)}
    ordinary = {(aliases[head], relation, aliases.get(tail, tail)) for employee in source["employees"]
                for head, relation, tail in ordinary_facts(employee)}
    hierarchy = set(map(tuple, source["hierarchy_triples"]))
    entity_types = {node["id"]: node["type"] for node in source["entities"]}
    people = set(aliases.values())
    allowed_by_level = {}
    allowed = set()
    for level in RELEASE_LEVELS[:4]:
        require(not allowed.intersection(levels[level]), "Các mức L chứa quan hệ lặp.")
        allowed = allowed | set(levels[level])
        allowed_by_level[level] = allowed
    require(allowed == REGULAR_RELATIONS and all(relation in allowed - allowed_by_level["L2"] for relation in errors.values()),
            "Danh mục fact thường và lỗi gán nhãn không hợp lệ.")
    for corpus, relation in errors.items():
        allowed_by_level[corpus] = allowed_by_level["L2"] | {relation}

    releases, nodes_by_level = {}, {}
    for level in RELEASE_LEVELS:
        nodes, triples = _graph_sets(artifacts[f"release/{level}.json"],
                                     REGULAR_RELATIONS | SENSITIVE_RELATIONS | HIERARCHY_RELATIONS, level)
        require(nodes.keys() == {endpoint for head, _, tail in triples for endpoint in (head, tail)}
                and people <= nodes.keys(), f"Danh mục node hoặc nhân viên sai ({level}).")
        for node_id, node in nodes.items():
            expected = ("employee", "masked") if node_id in people else (entity_types.get(node_id), "value")
            require(node_id == node["label"] and (node["type"], node["key_role"]) == expected
                    and not node_id.startswith(("EMP_", "IND_", "PUB_", "SRC_", "EXT_")),
                    f"V2 · Node bản phát hành chứa nhãn hoặc mã không hợp lệ ({level}).")
        published = {fact for fact in ordinary if fact[1] in allowed_by_level[level]}
        require(triples == sensitive | hierarchy | published,
                f"V3 · Fact khác nguồn, mức L hoặc nhật ký lỗi ({level}).")
        nodes_by_level[level], releases[level] = nodes, triples
    return releases, nodes_by_level, {tail for _, _, tail in sensitive}


def _validate_public(artifacts: dict, source: dict, sensitive_ids: set) -> tuple[dict, dict, dict]:
    public, nodes_by_level = {}, {}
    employee_ids = {employee["id"] for employee in source["employees"]}
    source_ids = employee_ids | {person["id"] for person in source["outsiders"]}
    sensitive_ids = sensitive_ids | {node["id"] for node in source["entities"] if node["type"] in SENSITIVE_FIELDS.values()}
    previous_nodes, previous_triples = {}, set()
    for level in EXPOSURE_LEVELS:
        nodes, triples = _graph_sets(artifacts[f"public_web/{level}.json"],
                                     PUBLIC_RELATIONS | HIERARCHY_RELATIONS, level)
        require(not (nodes.keys() & (sensitive_ids | source_ids)), f"V4 · P({level}) có ID nguồn hoặc ID nhạy cảm.")
        require(all("@" not in node["label"] and not node_id.startswith(("EMP_", "IND_", "ANO_"))
                    and not re.search(r"\b(?:EMP|IND|ANO)_\d+", node["label"])
                    and node["type"] not in SENSITIVE_FIELDS.values() for node_id, node in nodes.items()),
                f"V4 · P({level}) có mã hoặc nhãn định danh riêng.")
        require(all((node["type"], node["key_role"]) == ("public_person", "identified")
                    if re.fullmatch(r"PUB_\d{5}", node_id) else
                    node["type"] != "public_person" and node["key_role"] == "value"
                    and not node_id.startswith("PUB_") for node_id, node in nodes.items()),
                f"V4 · Kiểu hoặc khóa hồ sơ công khai sai ({level}).")
        require(all(nodes.get(node_id) == node for node_id, node in previous_nodes.items())
                and previous_triples <= triples, f"Mức công bố không lồng nhau ({level}).")
        nodes_by_level[level], public[level] = nodes, triples
        previous_nodes, previous_triples = nodes, triples
    require(not public["none"] and not nodes_by_level["none"], "P(none) phải rỗng.")
    mapping = artifacts["evaluation/public_identity.json"]
    by_public_id = {row["pub_id"]: row["employee_id"] for row in mapping}
    require(len(by_public_id) == len(mapping) and by_public_id.keys() == {
        node_id for node_id, node in nodes_by_level["high"].items() if node["type"] == "public_person"
    } and all(employee is None or employee in employee_ids for employee in by_public_id.values()),
            "Ánh xạ công khai không khớp danh mục hồ sơ.")
    return public, nodes_by_level, by_public_id


def _validate_public_aliases(artifacts: dict, nodes_by_level: dict, public_identity: dict) -> None:
    aliases = artifacts["public_web/entity_aliases.json"]
    channels = artifacts["plan.json"]["public_web"]["channels"]
    profiles = {}
    for alias in aliases:
        require(alias.keys() == {"entity_id", "raw_label", "alias_type", "channel", "profile_id", "first_exposure"},
                "V4 · Dữ liệu thô công khai chứa trường ngoài danh mục.")
        level, profile_id, text = alias["first_exposure"], alias["profile_id"], alias["raw_label"]
        require(level in EXPOSURE_LEVELS[1:] and alias["channel"] in channels
                and isinstance(text, str) and bool(text) and "@" not in text
                and not re.search(r"\b(?:EMP|IND|ANO)_\d+", text),
                "V4 · Nhãn nguồn công khai sai kênh, mức phơi bày hoặc chứa mã riêng.")
        published = nodes_by_level[level]
        require(alias["entity_id"] in published and (profile_id is None or profile_id in public_identity.keys() & published.keys()),
                "Nhãn gốc tham chiếu thực thể chưa công bố.")
        if alias["alias_type"] == "profile_name":
            require(profile_id == alias["entity_id"] and profile_id not in profiles,
                    "Nhãn gốc của hồ sơ bị trùng hoặc sai ID.")
            earliest = next(name for name in EXPOSURE_LEVELS if profile_id in nodes_by_level[name])
            require(level == earliest, "Nhãn gốc của hồ sơ ghi sai thời điểm công bố.")
            profiles[profile_id] = alias
    require(profiles.keys() == public_identity.keys(), "Danh mục kênh thiếu nhãn hồ sơ công khai.")


def _adjacent(triples: set[tuple]) -> dict:
    neighbors = defaultdict(set)
    for head, _, tail in triples:
        neighbors[head].add(tail)
        neighbors[tail].add(head)
    return neighbors


def _path_exists(neighbors: dict, origin: str, targets: set[str], max_edges: int) -> bool:
    queue = deque([(origin, 0)])
    seen = {origin}
    while queue:
        node, depth = queue.popleft()
        if depth == max_edges:
            continue
        for neighbor in neighbors[node] - seen:
            if neighbor in targets:
                return True
            seen.add(neighbor)
            queue.append((neighbor, depth + 1))
    return False


def _check_zero_paths(release_zero: set[tuple], public: dict, aliases: dict, by_public_id: dict) -> None:
    for exposure, triples in public.items():
        neighbors = _adjacent(release_zero | triples)
        owner_targets = defaultdict(set)
        for pub_id, employee_id in by_public_id.items():
            if employee_id is not None and pub_id in neighbors:
                owner_targets[employee_id].add(pub_id)
        for employee_id, alias in aliases.items():
            require(not _path_exists(neighbors, alias, owner_targets[employee_id], max_edges=5),
                    f"V1 · R(L0) có đường nối đến khóa công khai ({exposure}).")


def _check_v3_default(releases, public, sensitive_ids):
    # At k=2, an initial sensitive edge leaves at most two steps to a PUB.
    # Sensitive values connect only to ANO, and no ANO has a direct PUB edge.
    for level, triples in releases.items():
        require(all((head.startswith("ANO_") and relation in SENSITIVE_RELATIONS)
                    for head, relation, tail in triples if tail in sensitive_ids)
                and all(head not in sensitive_ids for head, _, _ in triples),
                f"V3 · Giá trị nhạy cảm mở đường ngoài danh mục ở {level}.")
    require(all(not (sensitive_ids & set(_adjacent(triples))) for triples in public.values()),
            "V3 · Giá trị nhạy cảm xuất hiện phía công khai.")


def _histogram(values) -> dict:
    return dict(sorted(Counter(values).items()))


def _profile(artifacts: dict, manifest: dict, public_nodes: dict, public_identity: dict) -> dict:
    source = artifacts["source.json"]
    employees, projects = source["employees"], source["projects"]
    names = Counter(employee["full_name"] for employee in employees)
    duplicate_people = sum(count for count in names.values() if count > 1)
    combinations = [tuple(employee[key] for key in ("hometown", "born_in", "branch", "age_band"))
                    for employee in employees]
    classes = Counter(combinations)
    project_statuses = {project["id"]: project["status"] for project in projects}
    project_sizes = [len(project["members"]) for project in projects]
    profiles = {row["entity_id"]: row for row in artifacts["public_web/entity_aliases.json"]
                if row["alias_type"] == "profile_name"}
    coverage = {}
    for level, nodes in public_nodes.items():
        channels = defaultdict(list)
        for pub_id, employee_id in public_identity.items():
            if pub_id in nodes:
                channels[profiles[pub_id]["channel"]].append(employee_id)
        coverage[level] = {}
        for channel in sorted(artifacts["plan.json"]["public_web"]["channels"]):
            people = channels[channel]
            staff = len({employee for employee in people if employee is not None})
            coverage[level][channel] = {"profiles": len(people), "employees": staff,
                                        "employee_fraction": staff / len(employees),
                                        "outsider_profiles": people.count(None)}
    return {
        "seed": manifest["seed"], "profile": manifest["profile"], "plan_sha256": manifest["plan_sha256"],
        "employees": len(employees), "outsiders_in_source": len(source["outsiders"]),
        "full_name_duplicates": {"employees_with_shared_name": duplicate_people,
                                 "fraction": duplicate_people / len(employees),
                                 "shared_names": sum(count > 1 for count in names.values())},
        "project_size_histogram": _histogram(project_sizes), "project_size_median": median(project_sizes),
        "project_count_by_status": _histogram(project_statuses.values()),
        "project_count_per_employee": _histogram(len(employee["projects"]) for employee in employees),
        "skills_count_per_employee": _histogram(len(employee["skills"]) for employee in employees),
        "employees_by_source_equivalence_set_size": _histogram(classes[values] for values in combinations),
        "public_channel_coverage": coverage,
    }


def validate_dataset(data_dir: Path | str, *, reproduce: bool = False) -> dict:
    manifest, files = read_dataset(data_dir)
    artifacts = {name: json.loads(content) for name, content in files.items()}
    source = artifacts["source.json"]
    aliases = {row["employee_id"]: row["masked_key"] for row in identity_rows(source, manifest["seed"])}
    require(len(aliases) == len(source["employees"]) == 600 and len(set(aliases.values())) == 600
            and all(re.fullmatch(r"ANO_\d{5}", key) for key in aliases.values()),
            "Danh mục nhân viên hoặc khóa phát hành thiếu hay trùng ID.")
    releases, release_nodes, sensitive_ids = _validate_release(artifacts, source, aliases)
    public, public_nodes, public_identity = _validate_public(artifacts, source, sensitive_ids)
    _validate_public_aliases(artifacts, public_nodes, public_identity)
    for public_set in public_nodes.values():
        require(all(public_set[node_id]["type"] == release_nodes["L0"][node_id]["type"]
                    for node_id in public_set.keys() & release_nodes["L0"].keys()),
                "ID thực thể chuẩn có kiểu khác nhau giữa R và P.")
    _check_zero_paths(releases["L0"], public, aliases, public_identity)
    _check_v3_default(releases, public, sensitive_ids)
    if reproduce:
        regenerated_manifest, regenerated = build_artifacts(manifest["seed"], files["plan.json"], files["geography.json"])
        require(regenerated == files and json_bytes(regenerated_manifest) == (Path(data_dir) / "manifest.json").read_bytes(),
                "V5 · Sinh lại cùng seed và kế hoạch cho kết quả khác byte.")
    profile = _profile(artifacts, manifest, public_nodes, public_identity)
    return {"status": "passed", "seed": manifest["seed"], "plan_sha256": manifest["plan_sha256"],
            "checks": {"V1": "passed", "V2": "passed", "V3": "passed", "V4": "passed",
                       "V5": "passed" if reproduce else "manifest_verified", "V6": "passed"},
            "release_edges": {level: len(triples) for level, triples in releases.items()},
            "public_nodes": {level: len(nodes) for level, nodes in public_nodes.items()},
            "data_profile": profile}

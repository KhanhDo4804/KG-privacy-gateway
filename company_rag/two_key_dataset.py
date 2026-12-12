"""Build deterministic Minh Hòa releases with separate named and masked keys."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from hashlib import sha256
import json
from pathlib import Path
import re

from risk_engine.two_key_policy import rule_witnesses

from .two_key_profile import collaboration_facts, derived_ordinary_facts, graph_density
from .v3_dataset import DATASET, EXPOSURE_LEVELS, GEOGRAPHY, ROOT, fingerprint, json_bytes, store_artifacts
from .v3_graphs import _rng, build_public_web, identity_rows
from .v3_source import build_source, ordinary_facts, sensitive_facts


PLAN = Path(__file__).with_name("plan_v3_2.json")
PRIVATE_ROOT = ROOT / "data/private"
DEFAULT_OUTPUT = PRIVATE_ROOT / "company_v3_2"
VERSION = "3.2.0"
STANDARD = "standard"
# v3.3 is a structural variant of v3.2: the same source, public KG and MOVE, with seven organisational
# relations also exported in the reverse direction. It has its own plan and its own data folder.
INVERSE = "inverse"
INVERSE_PLAN = Path(__file__).with_name("plan_v3_3.json")
INVERSE_OUTPUT = PRIVATE_ROOT / "company_v3_3"
INVERSE_VERSION = "3.3.0"


def plan_path(variant):
    return INVERSE_PLAN if variant == INVERSE else PLAN


def version_for(variant):
    return INVERSE_VERSION if variant == INVERSE else VERSION


def dataset_configuration(plan, seed, variant):
    corpora = plan["move"]["corpora"]
    if variant == INVERSE:
        if "inverse_relations" not in plan["release"] or seed not in (plan["default_seed"], *plan["sensitivity_seeds"]):
            raise ValueError("Seed hoặc kế hoạch không thuộc biến thể hai chiều v3.3.")
        return plan, corpora
    if variant == STANDARD:
        if seed not in (plan["default_seed"], *plan["sensitivity_seeds"]):
            raise ValueError("Seed không có trong kế hoạch Minh Hòa v3.2.")
        return plan, corpora
    size = plan["size_variants"].get(variant)
    if size is None or seed != size["seed"]:
        raise ValueError("Biến thể và seed không có trong kế hoạch Minh Hòa v3.2.")
    source = plan["source"]
    scaled = {**source, "employee_count": size["employee_count"],
              "projects": {**source["projects"], "count": size["project_count"],
                           "active_count": size["active_project_count"]}}
    return {**plan, "source": scaled}, {key: corpora[key] for key in size["corpora"]}


def destination_for(seed, variant):
    if variant == INVERSE:
        return INVERSE_OUTPUT / str(seed)
    return DEFAULT_OUTPUT / str(seed) if variant == STANDARD else DEFAULT_OUTPUT / variant / str(seed)


def identity_keys(source, seed, definition):
    """Keep the legacy masked numbers and assign source-ordered name suffixes."""
    names = Counter()
    rows = []
    people = {row["id"]: row for row in source["employees"]}
    suffix = definition["identified_key"]["duplicate_suffix_format"]
    for row in identity_rows(source, seed):
        name = people[row["employee_id"]]["full_name"]
        names[name] += 1
        identified = name + suffix.format(index=names[name]) if names[name] > 1 else name
        rows.append({**row, "identified_key": identified})
    return rows, names


@dataclass(frozen=True)
class BaseRelease:
    nodes: list[dict]
    triples: list[tuple]
    identities: list[dict]
    density: dict
    ordinary_relations: set[str]
    inverses: dict = field(default_factory=dict)


def build_base(source, plan, seed):
    definition = plan["release"]
    identities, names = identity_keys(source, seed, definition)
    named = {row["employee_id"]: row["identified_key"] for row in identities}
    masked = {row["employee_id"]: row["masked_key"] for row in identities}
    people = source["employees"]
    entities = {row["id"]: row["type"] for row in source["entities"]}
    kept = set(definition["ordinary_relations"])
    base = {triple for person in people for triple in ordinary_facts(person) if triple[1] in kept}
    derived, unresolved = derived_ordinary_facts(source)
    definitions = definition["derived_ordinary_relations"]
    if any(head not in named or entities.get(tail) != definitions[relation]["expected_tail_type"]
           for head, relation, tail in derived):
        raise ValueError("Quan hệ suy ra có đầu mút sai kiểu.")
    collaboration = collaboration_facts(source) if definition["collaboration"]["enabled"] else set()
    ordinary = base | derived | collaboration
    regular_relations = set(definition["ordinary_relations"]) | definitions.keys()
    if definition["collaboration"]["enabled"]:
        regular_relations.add(definition["collaboration"]["relation"])
    if not {relation for _, relation, _ in ordinary} <= regular_relations:
        raise ValueError("Danh mục quan hệ thường không khớp kế hoạch.")
    inverses = definition.get("inverse_relations", {})
    if set(inverses) - regular_relations or set(inverses.values()) & (regular_relations | set(definition["sensitive_relations"])):
        raise ValueError("Quan hệ chiều ngược trùng tên hoặc không có chiều xuôi trong kế hoạch.")
    forward = ordinary
    reverse = {(tail, inverses[relation], head) for head, relation, tail in forward if relation in inverses}
    ordinary = forward | reverse
    regular_relations |= set(inverses.values())

    roles = {key: "value" for key in entities}
    for keys, role in ((named.values(), "identified"), (masked.values(), "masked")):
        for key in keys:
            if (key in roles or "@" in key or any(char in key for char in "\t\r\n")
                    or key.startswith(tuple(definition["forbidden_prefixes"]))):
                raise ValueError("Khóa bản phát hành bị trùng hoặc chứa định danh bị cấm.")
            entities[key] = "employee"
            roles[key] = role

    sensitive = {(masked[head], relation, tail) for person in people
                 for head, relation, tail in sensitive_facts(person)}
    hierarchy = set(map(tuple, source["hierarchy_triples"]))
    triples = sorted(sensitive | hierarchy | {(named.get(head, head), relation, named.get(tail, tail))
                                              for head, relation, tail in ordinary})
    used = set(named.values()) | set(masked.values()) | {node for h, _, t in triples for node in (h, t)}
    nodes = [{"id": key, "label": key, "type": entities[key], "key_role": roles[key]} for key in sorted(used)]
    subjects = set(named)
    density = {"before": graph_density(base, subjects), "with_derived": graph_density(base | derived, subjects),
               "with_collaboration": graph_density(forward, subjects), "unresolved_teams": unresolved,
               "added_triples_by_relation": Counter(relation for _, relation, _ in derived | collaboration),
               "collaboration_pairs": len(collaboration) // 2,
               "distinct_duplicated_names": sum(count > 1 for count in names.values()),
               "people_with_duplicated_names": sum(count for count in names.values() if count > 1),
               "names_needing_suffix": len(people) - len(names)}
    if inverses:
        density["with_inverse"] = graph_density(ordinary, subjects)
        density["added_inverse_triples_by_relation"] = Counter(relation for _, relation, _ in reverse)
    return BaseRelease(nodes, triples, identities, density, regular_relations, dict(inverses))


def move_pools(base):
    """Index triple positions into the same singleton or reversed-pair units for both endpoints."""
    by_name = {row["identified_key"]: row["masked_key"] for row in base.identities}
    position = {triple: index for index, triple in enumerate(base.triples)}
    pools = {masked: set() for masked in by_name.values()}
    for index, (head, relation, tail) in enumerate(base.triples):
        if relation not in base.ordinary_relations:
            continue
        mirror = position.get((tail, relation, head))
        unit = tuple(sorted((index, mirror))) if mirror is not None and mirror != index else (index,)
        for endpoint in {head, tail} & by_name.keys():
            pools[by_name[endpoint]].add(unit)
    return pools


def apply_move(base, pools, seed, corpus, parameters, inherited=None):
    """Move whole selected units, following upstream quota and collision semantics."""
    by_masked = {row["masked_key"]: row["identified_key"] for row in base.identities}
    inherited = inherited or {}
    moved = dict(inherited)
    quotas = {}
    collisions = Counter()
    rng = _rng(seed, "move", corpus)
    for masked, named in sorted(by_masked.items()):
        units = sorted(pools[masked])
        size = sum(map(len, units))
        quota = min(parameters["fixed_k"], size) if "fixed_k" in parameters else int(round(size * parameters["rate"]))
        quotas[masked] = quota
        remaining = quota - sum(index in inherited for unit in units for index in unit)
        if remaining <= 0:
            continue
        available = [unit for unit in units if not any(index in inherited for index in unit)]
        rng.shuffle(available)
        for unit in available:
            if remaining <= 0:
                break
            remaining -= len(unit)
            if any(index in moved for index in unit):
                collisions[len(unit)] += 1
                continue
            for index in unit:
                head, relation, tail = base.triples[index]
                moved[index] = (masked, (masked if head == named else head, relation,
                                         masked if tail == named else tail))
    released = list(base.triples)
    events = []
    realized = Counter()
    by_relation = Counter()
    for index, (masked, after) in sorted(moved.items()):
        before = base.triples[index]
        events.append({"corpus": corpus, "subject": masked, "before": before, "after": after,
                       "inherited": index in inherited})
        released[index] = after
        realized[masked] += 1
        by_relation[before[1]] += 1
    statistics = {"moved_edges": len(moved), "inherited_edges": len(inherited),
                  "requested_edges": sum(quotas.values()), "collision_units": sum(collisions.values()),
                  "single_edge_collision_units": collisions[1], "mirror_pair_collision_units": collisions[2],
                  "collision_edges": collisions[1] + 2 * collisions[2],
                  "subjects_over_quota": sum(realized[key] > quota for key, quota in quotas.items()),
                  "subjects_under_quota": sum(realized[key] < quota for key, quota in quotas.items()),
                  "moved_edges_per_subject": dict(sorted(Counter(realized[key] for key in quotas).items())),
                  "moved_edges_by_relation": dict(sorted(by_relation.items()))}
    return {"nodes": base.nodes, "triples": sorted(released)}, events, statistics, moved


def check_reference(plan, seed, variant, files):
    pins = (plan["reference_inputs"]["company_v3_1_artifact_sha256"].get(str(seed), {})
            if variant in (STANDARD, INVERSE) else {})
    if any(fingerprint(files[name])["sha256"] != digest for name, digest in pins.items()):
        raise ValueError("Dữ liệu nguồn hoặc KG công khai không khớp các mốc SHA-256 v3.1.")


def build_artifacts(seed, variant, plan_raw, geography_raw):
    plan, corpora = dataset_configuration(json.loads(plan_raw), seed, variant)
    geography = json.loads(geography_raw)
    source = build_source(plan, geography, seed)
    public, public_identity, aliases = build_public_web(source, plan, geography, seed)
    entity_types = {row["id"]: row["type"] for row in source["entities"]}
    for graph in public.values():
        if any(node["id"] in entity_types and node["type"] != entity_types[node["id"]] for node in graph["nodes"]):
            raise ValueError("Kiểu node dùng chung giữa nguồn và KG công khai không khớp.")
    base = build_base(source, plan, seed)
    pools = move_pools(base)
    objects = {"source.json": source, "evaluation/identities.json": base.identities,
               "evaluation/public_identity.json": public_identity, "public_web/entity_aliases.json": aliases,
               **{f"public_web/{level}.json": public[level] for level in EXPOSURE_LEVELS}}
    moves = {}

    def add_corpus(corpus):
        if corpus in moves:
            return
        options = corpora[corpus]
        parent = options.get("inherits")
        if parent is not None:
            add_corpus(parent)
        graph, journal, statistics, moves[corpus] = apply_move(base, pools, seed, corpus, options, moves.get(parent))
        objects[f"release/{corpus}.json"] = graph
        objects[f"evaluation/move_events/{corpus}.json"] = journal
        objects[f"evaluation/rule_violations/{corpus}.json"] = rule_witnesses(graph, base.identities, journal)
        objects[f"move_profiles/{corpus}.json"] = statistics

    for corpus in corpora:
        add_corpus(corpus)
    files = {"plan.json": plan_raw, "geography.json": geography_raw,
             **{name: json_bytes(value) for name, value in objects.items()}}
    check_reference(plan, seed, variant, files)
    manifest = {"dataset": DATASET, "profile": "v3", "version": version_for(variant), "seed": seed, "variant": variant,
                "employees": len(source["employees"]), "corpora": sorted(corpora),
                "requirement_change": plan["requirement_change"], "plan_sha256": sha256(plan_raw).hexdigest(),
                "geography_sha256": sha256(geography_raw).hexdigest(),
                "files": {name: fingerprint(content) for name, content in sorted(files.items())}}
    return manifest, files


def private_path(path):
    root = Path(path).resolve()
    if root == PRIVATE_ROOT.resolve() or not root.is_relative_to(PRIVATE_ROOT.resolve()):
        raise ValueError("Bộ v3.2 chứa nhật ký MOVE nội bộ và phải nằm dưới data/private/.")
    return root


def read_dataset(data_dir):
    root = private_path(data_dir)
    manifest_path = root / "manifest.json"
    if not manifest_path.resolve().is_relative_to(root):
        raise ValueError("Manifest nằm ngoài thư mục dữ liệu v3.2.")
    manifest = json.loads(manifest_path.read_bytes())
    if (manifest.get("dataset"), manifest.get("profile"), manifest.get("version")) != (
            DATASET, "v3", version_for(manifest.get("variant"))):
        raise ValueError("Manifest không thuộc dữ liệu Minh Hòa v3.2 hoặc v3.3.")
    if type(manifest.get("seed")) is not int or not isinstance(manifest.get("variant"), str):
        raise ValueError("Manifest thiếu seed hoặc biến thể.")
    corpora = manifest["corpora"]
    if not isinstance(corpora, list) or not all(isinstance(item, str) and re.fullmatch(r"[a-z0-9_]+", item)
                                               for item in corpora) or len(set(corpora)) != len(corpora):
        raise ValueError("Danh mục corpus không hợp lệ.")
    expected = {"plan.json", "geography.json", "source.json", "evaluation/identities.json",
                "evaluation/public_identity.json", "public_web/entity_aliases.json",
                *(f"public_web/{level}.json" for level in EXPOSURE_LEVELS),
                *(f"{family}/{corpus}.json" for corpus in corpora
                  for family in ("release", "evaluation/move_events", "evaluation/rule_violations", "move_profiles"))}
    discovered = {path.relative_to(root).as_posix() for path in root.rglob("*") if path.is_file()}
    if manifest["files"].keys() != expected or discovered != expected | {"manifest.json"}:
        raise ValueError("Danh mục tệp dữ liệu v3.2 không khớp manifest.")
    files = {}
    for name in sorted(expected):
        path = root / name
        if not path.resolve().is_relative_to(root):
            raise ValueError("Tệp dữ liệu nằm ngoài thư mục v3.2.")
        files[name] = path.read_bytes()
        if fingerprint(files[name]) != manifest["files"][name]:
            raise ValueError(f"SHA-256 hoặc kích thước tệp v3.2 sai ({name}).")
    if any(sha256(files[f"{key}.json"]).hexdigest() != manifest[f"{key}_sha256"] for key in ("plan", "geography")):
        raise ValueError("SHA-256 kế hoạch hoặc địa danh sai.")
    return manifest, files


def generate(seed=None, out=None, variant=STANDARD):
    plan_raw = plan_path(variant).read_bytes()
    if seed is None:
        seed = json.loads(plan_raw)["default_seed"]
    destination = private_path(out if out is not None else destination_for(seed, variant))
    manifest, files = build_artifacts(seed, variant, plan_raw, GEOGRAPHY.read_bytes())
    return store_artifacts(destination, manifest, files, read_dataset)

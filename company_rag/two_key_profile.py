"""Measure two-key input structure offline and print aggregate counts only."""
from __future__ import annotations

from collections import Counter, defaultdict
from hashlib import sha256
import json
from statistics import median

from fb15k_demo.common import DEMO, corpus_path, load_upstream, read_json, triples

from .v3_dataset import DEFAULT_OUTPUT, EXPOSURE_LEVELS, PLAN, json_bytes, read_dataset
from .v3_graphs import build_public_web, identity_rows
from .v3_source import build_source, ordinary_facts, sensitive_facts, year_id


def derived_ordinary_facts(source):
    """Derive additional ordinary triples on source IDs and count unresolved teams."""
    people = source["employees"]
    heads = {person["department"]: person["id"] for person in people if person["is_department_head"]}
    team_leads = defaultdict(list)
    facts = {(project["leader"], "leads_project", project["id"]) for project in source["projects"]}
    facts.update((head, "heads_department", department) for department, head in heads.items())
    for person in people:
        employee_id = person["id"]
        facts.add((employee_id, "graduated_year", year_id(person["graduation_year"])))
        facts.add((employee_id, "works_in_city", person["work_city"]))
        if not person["is_department_head"] and person["manager"] == heads[person["department"]]:
            team_leads[person["team"]].append(employee_id)
    unresolved = 0
    for team in {person["team"] for person in people}:
        candidates = team_leads[team]
        if len(candidates) == 1:
            facts.add((candidates[0], "leads_team", team))
        else:
            unresolved += 1
    return facts, unresolved


def collaboration_pairs(source):
    return {tuple(sorted((project["leader"], member))) for project in source["projects"]
            for member in project["members"] if member != project["leader"]}


def collaboration_facts(source):
    return {triple for left, right in collaboration_pairs(source)
            for triple in ((left, "collaborates_with", right), (right, "collaborates_with", left))}


def graph_density(ordinary, subjects):
    degrees = dict.fromkeys(subjects, 0)
    neighbors = defaultdict(lambda: defaultdict(set))
    for head, relation, tail in ordinary:
        if head in subjects:
            degrees[head] += 1
            neighbors[head][tail].add(relation)
        if tail != head and tail in subjects:
            degrees[tail] += 1
            neighbors[tail][head].add(relation)
    multi = {subject: {node for node, relations in neighbors[subject].items() if len(relations) > 1}
             for subject in subjects}
    total = sum(map(len, multi.values()))
    between_people = {frozenset((subject, node)) for subject, nodes in multi.items()
                      for node in nodes & subjects if subject != node}
    return {
        "subjects": len(subjects),
        "ordinary_triples": len(ordinary),
        "subjects_with_multiple_relations_to_neighbor": sum(map(bool, multi.values())),
        "multiple_relation_pairs": total,
        "multiple_relation_pairs_between_subjects": len(between_people),
        "mean_multiple_relation_pairs": total / len(subjects),
        "median_ordinary_degree": median(degrees.values()),
    }


def profile_company(plan, seed):
    _, original = read_dataset(DEFAULT_OUTPUT / str(seed))
    geography = json.loads(original["geography.json"])
    source = build_source(plan, geography, seed)
    public, _, aliases = build_public_web(source, plan, geography, seed)
    preserved = {"source.json": source, "public_web/entity_aliases.json": aliases,
                 **{f"public_web/{level}.json": public[level] for level in EXPOSURE_LEVELS}}
    for path, content in preserved.items():
        expected = plan["reference_inputs"]["company_v3_1_artifact_sha256"][str(seed)][path]
        if json_bytes(content) != original[path] or sha256(original[path]).hexdigest() != expected:
            raise ValueError(f"Dữ liệu tham chiếu seed {seed} thay đổi ({path}).")

    people = source["employees"]
    subjects = {person["id"] for person in people}
    base = {fact for person in people for fact in ordinary_facts(person)
            if fact[1] in plan["release"]["ordinary_relations"]}
    masked_ids = {row["employee_id"]: row["masked_key"] for row in identity_rows(source, seed)}
    old_l3 = {tuple(row) for row in json.loads(original["release/L3.json"])["triples"]
              if row[1] in plan["release"]["ordinary_relations"]}
    if old_l3 != {(masked_ids[head], relation, masked_ids.get(tail, tail)) for head, relation, tail in base}:
        raise ValueError(f"Quan hệ thường hoặc mã ANO_ không khớp L3 ở seed {seed}.")

    added, unresolved_teams = derived_ordinary_facts(source)
    entity_types = {row["id"]: row["type"] for row in source["entities"]}
    definitions = plan["release"]["derived_ordinary_relations"]
    if any(head not in subjects or entity_types.get(tail) != definitions[relation]["expected_tail_type"]
           for head, relation, tail in added):
        raise ValueError(f"Quan hệ suy ra có đầu mút sai kiểu ở seed {seed}.")
    public_overlap = {}
    for exposure in EXPOSURE_LEVELS:
        public_types = {row["id"]: row["type"] for row in public[exposure]["nodes"]}
        shared = entity_types.keys() & public_types.keys()
        if any(entity_types[node] != public_types[node] for node in shared):
            raise ValueError(f"ID thực thể khác kiểu giữa G_src và P({exposure}) ở seed {seed}.")
        public_overlap[exposure] = {
            relation: len({tail for _, predicate, tail in added if predicate == relation and tail in shared})
            for relation in definitions
        }

    regular = base | added
    sensitive_anchors = {tail for person in people for _, _, tail in sensitive_facts(person)}
    ordinary_nodes = {node for head, _, tail in regular | set(map(tuple, source["hierarchy_triples"]))
                      for node in (head, tail)}
    names = Counter(person["full_name"] for person in people)
    identified_ids = {f"{name} ({index})" if index > 1 else name
                      for name, count in names.items() for index in range(1, count + 1)}
    if (len(identified_ids) != len(people) or identified_ids & (entity_types.keys() | set(masked_ids.values()))
            or any("@" in name or name.startswith(tuple(plan["release"]["forbidden_prefixes"]))
                   for name in identified_ids)):
        raise ValueError(f"Node tên va chạm hoặc chứa định danh bị cấm ở seed {seed}.")

    collaborations = collaboration_pairs(source)
    with_collaboration = regular | collaboration_facts(source)
    return {
        "before": graph_density(base, subjects),
        "after": graph_density(regular, subjects),
        "with_collaboration": graph_density(with_collaboration, subjects),
        "added_triples_by_relation": Counter(relation for _, relation, _ in added),
        "paired_triples_by_relation": Counter(relation for head, relation, tail in added
                                              if (head, definitions[relation]["paired_relation"], tail) in base),
        "unresolved_teams": unresolved_teams,
        "public_shared_entity_ids_per_relation": public_overlap,
        "distinct_duplicated_names": sum(count > 1 for count in names.values()),
        "people_with_duplicated_names": sum(count for count in names.values() if count > 1),
        "names_needing_suffix": len(people) - len(names),
        "ordinary_sensitive_anchor_overlap": len(ordinary_nodes & sensitive_anchors),
        "proposed_collaboration_pairs": len(collaborations),
        "proposed_collaboration_triples": 2 * len(collaborations),
    }


def profile_fb15k(pins):
    for corpus, expected in pins.items():
        summary = DEMO / "corpora" / corpus / "summary.json"
        if sha256(summary.read_bytes()).hexdigest() != expected:
            raise ValueError(f"SHA-256 summary FB15k không khớp Phase 0 ({corpus}).")
    corpus = corpus_path("00")
    victims = set(read_json(corpus / "victims.json").values())
    masking = load_upstream("phase_m_fb15k_masking", "corpus/step2_conditional_mask.py")
    sensitive = set(masking.SENSITIVE_RELATIONS)
    ordinary = {triple for triple in triples(corpus / "train.txt") if triple[1] not in sensitive}
    return graph_density(ordinary, victims)


def main():
    plan_bytes = PLAN.with_name("plan_v3_2.json").read_bytes()
    plan = json.loads(plan_bytes)
    seeds = sorted(map(int, plan["reference_inputs"]["company_v3_1_artifact_sha256"]))
    result = {
        "plan_sha256": sha256(plan_bytes).hexdigest(),
        "minh_hoa": {seed: profile_company(plan, seed) for seed in seeds},
        "fb15k_00": profile_fb15k(plan["reference_inputs"]["fb15k_summary_sha256"]),
    }
    print(json.dumps(result, ensure_ascii=True, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

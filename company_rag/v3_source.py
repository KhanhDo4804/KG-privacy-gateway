"""Generate the private, fictional employee graph from the fixed v3 plan."""

from __future__ import annotations

from collections import Counter, defaultdict
from math import log
from random import Random
from statistics import median


def year_id(year: int) -> str:
    return f"YEAR_{year}"


def ordinary_facts(employee: dict) -> list[tuple[str, str, str]]:
    employee_id = employee["id"]
    attributes = (
        ("belongs_to_department", employee["department"]),
        ("member_of_team", employee["team"]),
        ("works_at_branch", employee["branch"]),
        ("has_job_title", employee["job_title"]),
        ("has_level", employee["level"]),
        ("joined_year", year_id(employee["joined_year"])),
        ("age_band", employee["age_band"]),
        ("hometown", employee["hometown"]),
        ("born_in", employee["born_in"]),
        ("graduated_from", employee["school"]),
    )
    facts = [(employee_id, relation, entity) for relation, entity in attributes]
    facts.extend((employee_id, "works_on_project", project) for project in employee["projects"])
    facts.extend((employee_id, "has_skill", skill) for skill in employee["skills"])
    if employee["manager"] is not None:
        facts.append((employee_id, "reports_to", employee["manager"]))
    return facts


def sensitive_facts(employee: dict) -> list[tuple[str, str, str]]:
    attributes = (
        ("has_medical_condition", "medical_condition"),
        ("receives_treatment", "treatment"),
        ("has_disability_status", "disability_status"),
        ("salary_band", "salary_band"),
    )
    return [(employee["id"], relation, employee[field])
            for relation, field in attributes if employee[field] is not None]


def _entity(entity_id, entity_type, label):
    return {"id": entity_id, "type": entity_type, "label": label}


def _age_band_id(band):
    return f"AGE_{band['min']}_{band['max']}"


def _weighted(count, shares):
    """Use the largest remainders to turn branch shares into exact counts."""
    weight = sum(shares)
    quotas = [count * share / weight for share in shares]
    counts = [int(quota) for quota in quotas]
    order = sorted(range(len(shares)), key=lambda index: quotas[index] - counts[index], reverse=True)
    for index in order[:count - sum(counts)]:
        counts[index] += 1
    return counts


def _even(count, buckets):
    quotient, remainder = divmod(count, buckets)
    return [quotient + (index < remainder) for index in range(buckets)]


def _name(rng, config, gender):
    weights = config["family_name_weights"]
    family = rng.choices(list(weights), weights=list(weights.values()))[0]
    middle = rng.choice(config["middle_names"][gender])
    given = rng.choice(config["given_names"][gender])
    return {"family_name": family, "middle_name": middle, "given_name": given,
            "full_name": f"{family} {middle} {given}"}


def _relative_region(rng, records, region, probability):
    choose_local = rng.random() < probability
    return [row for row in records if (row["region"] == region) == choose_local]


def _geography(rng, config, provinces, universities, work_city):
    work_region = provinces[work_city]["region"]
    region_provinces = _relative_region(rng, provinces.values(), work_region,
                                       config["hometown_same_region_probability"])
    weights = [config["hometown_work_city_weight"] if row["id"] == work_city else 1
               for row in region_provinces]
    hometown = rng.choices(region_provinces, weights=weights)[0]
    birth_province = hometown
    if rng.random() >= config["birth_same_province_probability"]:
        birth_province = rng.choice([row for row in provinces.values() if row != hometown])
    school = rng.choice(_relative_region(rng, universities, work_region,
                                         config["school_same_region_probability"]))
    return {"work_city": work_city, "hometown": hometown["id"], "birth_province": birth_province["id"],
            "born_in": rng.choice(birth_province["communes"])["id"], "school": school["id"]}


def _career(rng, config, year, founded):
    age = round(rng.triangular(config["age_min"], config["age_max"], config["age_mode"]))
    birth_year = year - age
    graduation_year = birth_year + min(age, rng.randint(*config["graduation_age_range"]))
    earliest_join = max(founded, graduation_year)
    latest_join = year
    if rng.random() < config["direct_join_probability"]:
        latest_join = min(year, earliest_join + config["direct_join_max_delay_years"])
    joined_year = rng.randint(earliest_join, latest_join)
    band = next(band for band in config["bands"] if band["min"] <= age <= band["max"])
    return {"birth_year": birth_year, "age_band": _age_band_id(band),
            "graduation_year": graduation_year, "joined_year": joined_year}


def _skill_catalog(config):
    groups = config["groups"]
    skills = []
    for group in groups:
        for label in group["skills"]:
            skills.append({"id": f"SKILL_{len(skills) + 1:02}", "label": label, "group": group["id"]})
    # Interleave groups so common skills are distributed across job families.
    ranked = sorted(skills, key=lambda skill: next(group["skills"].index(skill["label"])
                                                   for group in groups if group["id"] == skill["group"]))
    return ranked


def _skills(rng, config, catalog, preferred_groups):
    candidates = [row["id"] for row in catalog]
    weights = [rank ** -config["zipf_exponent"]
               * (config["department_preference"] if row["group"] in preferred_groups else 1)
               for rank, row in enumerate(catalog, 1)]
    selected = []
    for _ in range(rng.randint(config["minimum_per_employee"], config["maximum_per_employee"])):
        index = rng.choices(range(len(candidates)), weights=weights)[0]
        selected.append(candidates.pop(index))
        weights.pop(index)
    return sorted(selected)


def _title_id(department_id, level):
    return f"TITLE_{department_id}_{level.upper()}"


def _make_employees(rng, config, provinces, universities, skills, year):
    employees = []
    teams = []
    branches = config["branches"]
    department_rows = config["departments"]
    branch_sizes = _weighted(config["employee_count"], [branch["share"] for branch in branches])
    for branch, branch_size in zip(branches, branch_sizes):
        departments = [row for row in department_rows if row["branch"] == branch["id"]]
        for department, department_size in zip(departments, _even(branch_size, len(departments))):
            team_ids = []
            for number in range(1, rng.randint(*config["teams_per_department"]) + 1):
                team = f"TEAM_{department['id']}_{number:02}"
                teams.append({"id": team, "label": f"{department['label']} · Nhóm {number}",
                              "department": department["id"]})
                team_ids.append(team)
            for index in range(department_size):
                employee_id = f"SRC_{len(employees) + 1:05}"
                gender = "female" if rng.random() < config["names"]["female_probability"] else "male"
                employees.append({
                    "id": employee_id,
                    **_name(rng, config["names"], gender),
                    "gender": gender,
                    "email": f"nhanvien-{len(employees) + 1:05}@{config['email_domain']}",
                    "organization": config["company"]["id"],
                    "branch": branch["id"],
                    "department": department["id"],
                    "team": team_ids[index % len(team_ids)],
                    "is_technical": department["category"] == "technical",
                    "is_business": department["category"] == "business",
                    **_geography(rng, config["geography"], provinces, universities, branch["city"]),
                    **_career(rng, config["career"], year, config["company"]["founded_year"]),
                    "skills": _skills(rng, config["skill_model"], skills, department["skill_groups"]),
                    "projects": [],
                })
    _assign_managers(employees, config, year)
    return employees, teams


def _assign_managers(employees, config, year):
    def seniority(employee):
        return employee["joined_year"], employee["birth_year"], employee["id"]

    departments = defaultdict(list)
    for employee in employees:
        departments[employee["department"]].append(employee)
    heads = {department: min(members, key=seniority) for department, members in departments.items()}
    executive_id = heads[config["executive_department"]]["id"]
    levels = config["career"]["level_min_tenure_years"]
    for department, members in departments.items():
        head = heads[department]
        teams = defaultdict(list)
        for employee in members:
            if employee is not head:
                teams[employee["team"]].append(employee)
        leads = {team: min(group, key=seniority) for team, group in teams.items()}
        for employee in members:
            lead = leads.get(employee["team"])
            is_head = employee is head
            if is_head:
                level = "manager"
                manager = executive_id if employee["id"] != executive_id else None
            elif employee is lead:
                level = "lead"
                manager = head["id"]
            else:
                tenure = year - employee["joined_year"]
                level = max((key for key, threshold in levels.items() if tenure >= threshold),
                            key=levels.__getitem__)
                manager = lead["id"]
            employee.update(level=f"LEVEL_{level.upper()}", job_title=_title_id(department, level),
                            manager=manager, is_department_head=is_head)


def _project_sizes(rng, config, employees):
    count = len(employees)
    active_count = config["active_count"]
    minimum_extra, maximum_extra = config["active_additional_share_range"]
    active_membership_min, active_membership_max = config["active_per_employee"]
    completed_membership_max = config["completed_per_employee"][1]
    active_seats_min = count * (active_membership_min + minimum_extra)
    active_seats_max = min(count * (active_membership_min + maximum_extra),
                           count * active_membership_max)
    median_min, median_max = config["realized_median_range"]
    for _ in range(config["max_draws"]):
        sizes = [min(config["size_max"], max(config["size_min"],
                     round(rng.lognormvariate(log(config["size_median"]), config["size_sigma"]))))
                 for _ in range(config["count"])]
        if (active_seats_min <= sum(sizes[:active_count]) <= active_seats_max
                and sum(sizes[active_count:]) <= count * completed_membership_max
                and median_min <= median(sizes) <= median_max):
            return sizes
    raise ValueError("Không lấy được lô quy mô dự án phù hợp với số chỗ đã khai báo.")


def _build_projects(rng, config, employees):
    sizes = _project_sizes(rng, config, employees)
    active_count = config["active_count"]
    project_members = [[] for _ in sizes]
    seats = [index for index, size in enumerate(sizes[:active_count]) for _ in range(size)]
    rng.shuffle(seats)
    people = rng.sample(employees, len(employees))
    # Allocate one active seat to every employee before offering any second seats.
    for index, employee in zip(seats, people):
        project_members[index].append(employee["id"])
    available = [employee["id"] for employee in people]
    for index in seats[len(people):]:
        eligible = [employee for employee in available if employee not in project_members[index]]
        selected = rng.choice(eligible)
        project_members[index].append(selected)
        available.remove(selected)
    completed_counts = Counter()
    for index in range(active_count, len(sizes)):
        eligible = [employee["id"] for employee in people
                    if completed_counts[employee["id"]] < config["completed_per_employee"][1]]
        members = rng.sample(eligible, sizes[index])
        project_members[index].extend(members)
        completed_counts.update(members)

    people_by_id = {employee["id"]: employee for employee in employees}
    clients = [_entity(f"CLIENT_{index:02}", "client", name)
               for index, name in enumerate(config["clients"], 1)]
    projects = []
    for index, members in enumerate(project_members, 1):
        project_id = f"PROJ_{index:02}"
        has_client = rng.random() < config["client_probability"]
        client = rng.choice(clients)["id"] if has_client else None
        public_name = f"{config['public_name_prefix']} {index:02}" if has_client else None
        leader = min(members, key=lambda employee: (people_by_id[employee]["joined_year"], employee))
        for employee in members:
            people_by_id[employee]["projects"].append(project_id)
        projects.append({"id": project_id, "label": f"{config['internal_name_prefix']} {index:02}",
                         "status": "active" if index <= active_count else "completed",
                         "members": sorted(members), "leader": leader, "client": client,
                         "public_name": public_name})
    return projects, clients


def _assign_hr(rng, config, employees, conditions, treatments):
    payroll = []
    bands = config["salary_bands"]
    for employee in employees:
        level = employee["level"].removeprefix("LEVEL_").lower()
        base = rng.randint(*config["base_monthly_amount_range_vnd"][level])
        variation = config["monthly_variation"]
        amounts = [round(base * rng.uniform(1 - variation, 1 + variation)) for _ in config["payroll_months"]]
        payroll.extend({"employee_id": employee["id"], "month": month, "amount_vnd": amount}
                       for month, amount in zip(config["payroll_months"], amounts))
        salary = sum(amounts) / len(amounts)
        band = max((row for row in bands if row["min_vnd"] <= salary), key=lambda row: row["min_vnd"])
        condition = rng.choice(conditions)["id"] if rng.random() < config["medical_probability"] else None
        receives_treatment = condition and rng.random() < config["treatment_when_medical_probability"]
        treatment = rng.choice(treatments)["id"] if receives_treatment else None
        disability = "DISABILITY_YES" if rng.random() < config["disability_probability"] else None
        employee.update(salary_band=band["id"], medical_condition=condition,
                        treatment=treatment, disability_status=disability)
    return payroll


def _make_outsiders(rng, config, employees, provinces, universities, skills, employers, year):
    outsider_plan = config["outsiders"]
    branches = config["branches"]
    shares = [branch["share"] for branch in branches]
    people_by_gender = {gender: [person for person in employees if person["gender"] == gender]
                        for gender in ("female", "male")}
    outsiders = []
    for index in range(1, len(employees) * outsider_plan["count_multiplier"] + 1):
        gender = "female" if rng.random() < config["names"]["female_probability"] else "male"
        if rng.random() < outsider_plan["employee_name_collision_probability"] and people_by_gender[gender]:
            matched = rng.choice(people_by_gender[gender])
            name = {field: matched[field] for field in ("family_name", "middle_name", "given_name", "full_name")}
        else:
            name = _name(rng, config["names"], gender)
        city = rng.choices(branches, weights=shares)[0]["city"]
        department = rng.choice(config["departments"])
        career = _career(rng, config["career"], year, config["company"]["founded_year"])
        tenure = year - career["joined_year"]
        levels = config["career"]["level_min_tenure_years"]
        level = max((key for key, threshold in levels.items() if tenure >= threshold), key=levels.__getitem__)
        outsiders.append({
            "id": f"EXT_{index:05}",
            **name,
            "gender": gender,
            **_geography(rng, config["geography"], provinces, universities, city),
            **career,
            "job_title": _title_id(department["id"], level),
            "skills": _skills(rng, config["skill_model"], skills, department["skill_groups"]),
            "organization": rng.choice(employers)["id"],
            "former_employee": rng.random() < outsider_plan["former_employee_probability"],
            "is_technical": department["category"] == "technical",
            "is_business": department["category"] == "business",
        })
    return outsiders


def build_source(plan: dict, geo: dict, seed: int) -> dict:
    """Return canonical non-person entities, private source rows, and hierarchy triples."""
    config = plan["source"]
    year = plan["reference_year"]
    provinces = {row["id"]: row for row in geo["provinces"]}
    universities = [{"id": f"SCHOOL_{index:02}", **row}
                    for index, row in enumerate(config["universities"], 1)]
    skills = _skill_catalog(config["skill_model"])
    employees, teams = _make_employees(Random(f"mach-v3:{seed}:employees"), config, provinces,
                                       universities, skills, year)
    projects, clients = _build_projects(Random(f"mach-v3:{seed}:projects"), config["projects"], employees)
    hr = config["hr"]
    conditions = [_entity(f"MEDICAL_{index:02}", "medical_condition", label)
                  for index, label in enumerate(hr["medical_groups"], 1)]
    treatments = [_entity(f"TREATMENT_{index:02}", "treatment", label)
                  for index, label in enumerate(hr["treatment_categories"], 1)]
    payroll = _assign_hr(Random(f"mach-v3:{seed}:hr"), hr, employees, conditions, treatments)
    employers = [_entity(f"ORG_OUTSIDE_{index:02}", "organization", name)
                 for index, name in enumerate(config["outsiders"]["organizations"], 1)]
    outsiders = _make_outsiders(Random(f"mach-v3:{seed}:outsiders"), config, employees, provinces,
                               universities, skills, employers, year)

    company = config["company"]
    entities = [_entity(company["id"], "organization", company["label"]), *employers, *clients]
    hierarchy = []
    for province in provinces.values():
        entities.append(_entity(province["id"], "province", province["label"]))
        entities.extend(_entity(row["id"], "commune", row["label"]) for row in province["communes"])
        hierarchy.extend((row["id"], "commune_in_province", province["id"])
                         for row in province["communes"])
    for branch in config["branches"]:
        entities.append(_entity(branch["id"], "branch", branch["label"]))
        hierarchy.append((branch["id"], "branch_in_organization", company["id"]))
    titles = {"junior": "Chuyên viên", "senior": "Chuyên viên cao cấp", "lead": "Phụ trách chuyên môn",
              "manager": "Trưởng phòng"}
    for department in config["departments"]:
        entities.append(_entity(department["id"], "department", department["label"]))
        hierarchy.append((department["id"], "department_in_branch", department["branch"]))
        entities.extend(_entity(_title_id(department["id"], level), "job_title",
                                f"{title} · {department['label']}") for level, title in titles.items())
    for team in teams:
        entities.append(_entity(team["id"], "team", team["label"]))
        hierarchy.append((team["id"], "team_in_department", team["department"]))
    for project in projects:
        entities.append(_entity(project["id"], "project", project["label"]))
        if project["client"] is not None:
            hierarchy.append((project["id"], "project_for_client", project["client"]))
    groups = config["skill_model"]["groups"]
    entities.extend(_entity(f"SKILL_GROUP_{row['id'].upper()}", "skill_group", row["label"])
                    for row in groups)
    for skill in skills:
        entities.append(_entity(skill["id"], "skill", skill["label"]))
        hierarchy.append((skill["id"], "skill_in_group", f"SKILL_GROUP_{skill['group'].upper()}"))
    entities.extend(_entity(row["id"], "university", row["label"]) for row in universities)
    entities.extend(_entity(f"LEVEL_{name.upper()}", "level", name) for name in titles)
    entities.extend(_entity(_age_band_id(row), "age_band", f"{row['min']}–{row['max']} tuổi")
                    for row in config["career"]["bands"])
    earliest_year = year - config["career"]["age_max"] + config["career"]["graduation_age_range"][0]
    entities.extend(_entity(year_id(value), "year", str(value)) for value in range(earliest_year - 1, year + 2))
    entities.extend([*conditions, *treatments, _entity("DISABILITY_YES", "disability_status",
                                                    hr["disability_positive_label"])])
    entities.extend(_entity(row["id"], "salary_band", row["label"]) for row in hr["salary_bands"])
    return {"entities": sorted(entities, key=lambda row: row["id"]), "employees": employees,
            "hierarchy_triples": sorted(hierarchy), "projects": projects, "outsiders": outsiders,
            "payroll": payroll}

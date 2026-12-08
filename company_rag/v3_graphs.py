"""Build synthetic release and public graphs without consulting evaluation results."""
from __future__ import annotations

from collections import Counter, defaultdict, deque
from hashlib import sha256
import json
import random
import unicodedata

from .v3_source import ordinary_facts, sensitive_facts, year_id


EXPOSURES = ("none", "low", "mid", "high")


ANON_PREFIX = "ANO_"


def _rng(seed, *scope):
    value = json.dumps([seed, *scope], ensure_ascii=False, separators=(",", ":"))
    return random.Random(int.from_bytes(sha256(value.encode("utf-8")).digest(), "big"))


def identity_rows(source, seed):
    employees = sorted(source["employees"], key=lambda row: row["id"])
    numbers = list(range(1, len(employees) + 1))
    # The RNG scope keeps its original "IND" label so the ANO_ numbers match the earlier release order.
    _rng(seed, "release_aliases", "IND").shuffle(numbers)
    return [{"employee_id": row["id"], "masked_key": f"{ANON_PREFIX}{number:05d}"}
            for row, number in zip(employees, numbers)]


def build_releases(source, plan, seed):
    employees = source["employees"]
    aliases = {row["employee_id"]: row["masked_key"] for row in identity_rows(source, seed)}
    entities = {row["id"]: row["type"] for row in source["entities"]}
    entities.update(dict.fromkeys(aliases.values(), "employee"))
    common = set(map(tuple, source["hierarchy_triples"]))
    common.update((aliases[head], relation, tail) for employee in employees
                  for head, relation, tail in sensitive_facts(employee))
    ordinary = defaultdict(set)
    for employee in employees:
        for head, relation, tail in ordinary_facts(employee):
            ordinary[relation].add((aliases[head], relation, aliases.get(tail, tail)))
    releases, label_errors = {}, []
    facts = common.copy()
    for level, added in plan["release"]["levels"].items():
        facts.update(triple for relation in added for triple in ordinary[relation])
        releases[level] = facts.copy()
    for corpus, relation in sorted(plan["release"]["label_errors"].items()):
        releases[corpus] = releases["L2"] | ordinary[relation]
        label_errors.append({"corpus": corpus, "base_level": "L2", "relation": relation})
    output = {}
    for level, triples in releases.items():
        used = {node for head, _, tail in triples for node in (head, tail)}
        nodes = [{"id": node, "label": node, "type": entities[node],
                  "key_role": "masked" if node.startswith(ANON_PREFIX) else "value"} for node in sorted(used)]
        output[level] = {"nodes": nodes, "triples": sorted(triples)}
    return output, label_errors


def _without_accents(name):
    normalized = unicodedata.normalize("NFD", name.translate(str.maketrans("đĐ", "dD")))
    return "".join(char for char in normalized if not unicodedata.combining(char))


def _record_earliest(records, item, level):
    records[item] = min(records.get(item, level), level)


class _PublicGraph:
    def __init__(self, source, plan, geo, seed):
        self.seed = seed
        publication = plan["public_web"]
        self.channels = publication["channels"]
        self.noise = publication["noise"]
        self.exposure = [publication["exposure_multipliers"][level] for level in EXPOSURES]
        self.employees = {person["id"]: person for person in sorted(source["employees"], key=lambda row: row["id"])}
        self.outsiders = sorted(source["outsiders"], key=lambda row: row["id"])
        self.projects = {row["id"]: row for row in sorted(source["projects"], key=lambda row: row["id"])}
        self.entities = {row["id"]: row for row in source["entities"]}
        self.company_id = next(iter(self.employees.values()))["organization"]
        self.project_leads = {row["leader"] for row in self.projects.values()}
        self.public_project_names = {row["id"]: row["public_name"] for row in self.projects.values()
                                     if row["public_name"]}
        self.job_titles = sorted(row["id"] for row in self.entities.values() if row["type"] == "job_title")
        self.skill_counts = Counter(skill for person in self.employees.values() for skill in person["skills"])
        self.legacy_names = {row["id"]: sorted(set(row["legacy_aliases"]) - {row["label"]})
                             for row in geo["provinces"]}
        self.parents = defaultdict(list)
        for head, relation, tail in source["hierarchy_triples"]:
            # Publishing a technical project mention does not publish its client.
            if relation != "project_for_client":
                self.parents[head].append((head, relation, tail))

        # Bound the ID pool by one profile per person in each eligible channel,
        # plus the project leader and named members in each press release.
        press_cap = 1 + self.channels["press"]["member_range"][1]
        profile_cap = 4 * len(self.employees) + 2 * len(self.outsiders) + press_cap * len(self.projects)
        self.numbers = iter(_rng(seed, "public_aliases").sample(range(1, 100000), profile_cap))
        self.profiles = {}
        self.triples = {}
        self.aliases = {}

    def _first_level(self, chance, *key):
        draw = _rng(self.seed, "publication", *key).random()
        return next((level for level in range(1, len(EXPOSURES))
                     if draw < min(chance * self.exposure[level], 1)), None)

    def _raw_profile_name(self, person, profile_id):
        rng = _rng(self.seed, "public_name", profile_id)
        given = person["given_name"]
        middle = person["middle_name"]
        if rng.random() < self.noise["english_name"]:
            given = rng.choice(self.noise["english_given_names"][person["gender"]])
        if rng.random() < self.noise["omit_middle_name"]:
            middle = ""
        name = " ".join(part for part in (person["family_name"], middle, given) if part)
        return _without_accents(name) if rng.random() < self.noise["accentless_name"] else name

    def _profile(self, person, channel, level):
        profile_id = f"PUB_{next(self.numbers):05d}"
        employee_id = person["id"] if person["id"] in self.employees else None
        self.profiles[profile_id] = (person["full_name"], employee_id, level)
        self._alias(profile_id, self._raw_profile_name(person, profile_id), "profile_name",
                    channel, profile_id, level)
        return profile_id

    def _alias(self, entity_id, label, kind, channel, profile_id, level):
        _record_earliest(self.aliases, (entity_id, label, kind, channel, profile_id), level)

    def _fact(self, profile_id, channel, relation, tail, profile_level):
        chance = self.channels[channel]["facts"][relation]
        level = self._first_level(chance, profile_id, relation, tail)
        if level is not None:
            first = max(level, profile_level)
            _record_earliest(self.triples, (profile_id, relation, tail), first)
            return first
        return None

    def _facts(self, profile_id, channel, profile_level, facts):
        for relation, tail in facts:
            self._fact(profile_id, channel, relation, tail, profile_level)

    def _job_title(self, person, profile_id):
        rng = _rng(self.seed, "stale_title", profile_id)
        title = person["job_title"]
        if rng.random() < self.noise["stale_job_or_project"]:
            alternatives = [candidate for candidate in self.job_titles if candidate != title]
            if alternatives:
                title = rng.choice(alternatives)
        return title

    def professional(self, person, outside=False):
        channel = "professional"
        if outside:
            # Hold the unrelated professional candidate pool fixed across e > none.
            level = 1
        else:
            category = "technical_or_business" if person["is_technical"] or person["is_business"] else "other"
            level = self._first_level(self.channels[channel]["profile_probability"][category], channel, person["id"])
        if level is None:
            return
        profile = self._profile(person, channel, level)
        years = _rng(self.seed, "stale_join_year", profile)
        joined = person["joined_year"]
        if years.random() < self.noise["joined_year_off_by_one"]:
            joined += years.choice((-1, 1))
        organization = self.company_id if person.get("former_employee") else person["organization"]
        facts = [("works_at_company", organization), ("has_job_title", self._job_title(person, profile)),
                 ("works_in_city", person["work_city"]), ("graduated_from", person["school"]),
                 ("graduated_year", year_id(person["graduation_year"])), ("joined_year", year_id(joined))]
        facts.extend(("has_skill", skill) for skill in person["skills"])
        self._facts(profile, channel, level, facts)

    def team(self, person):
        if not (person["is_department_head"] or person["id"] in self.project_leads):
            return
        channel = "company_team"
        level = self._first_level(self.channels[channel]["profile_probability"], channel, person["id"])
        if level is not None:
            profile = self._profile(person, channel, level)
            self._facts(profile, channel, level, [("has_job_title", self._job_title(person, profile)),
                                                   ("belongs_to_department", person["department"])])

    def social(self, person):
        channel = "social"
        level = self._first_level(self.channels[channel]["profile_probability"], channel, person["id"])
        if level is None:
            return
        profile = self._profile(person, channel, level)
        rng = _rng(self.seed, "social_spelling", profile)
        birth = person["birth_province"] if rng.random() < self.channels[channel]["birth_province_probability"] else person["born_in"]
        hometown = person["hometown"]
        self._facts(profile, channel, level, [("born_in", birth), ("graduated_from", person["school"]),
                                               ("works_in_city", person["work_city"])])
        hometown_level = self._fact(profile, channel, "hometown", hometown, level)
        options = self.legacy_names[hometown]
        if hometown_level is not None and options and rng.random() < self.noise["legacy_hometown"]:
            self._alias(hometown, rng.choice(options), "province_alias", channel, profile, hometown_level)

    def technical(self, person):
        if not person["is_technical"]:
            return
        channel = "technical"
        level = self._first_level(self.channels[channel]["profile_probability"], channel, person["id"])
        if level is None:
            return
        profile = self._profile(person, channel, level)
        rare_max = self.channels[channel]["rare_skill_max_fraction"] * len(self.employees)
        self._facts(profile, channel, level, [("has_skill", skill) for skill in person["skills"]
                                               if self.skill_counts[skill] <= rare_max])
        projects = sorted(set(person["projects"]) & self.public_project_names.keys())
        rng = _rng(self.seed, "technical_stale_project", profile)
        if projects and rng.random() < self.noise["stale_job_or_project"]:
            alternatives = sorted(self.public_project_names.keys() - set(person["projects"]))
            if alternatives:
                projects[rng.randrange(len(projects))] = rng.choice(alternatives)
        for project in projects:
            first = self._fact(profile, channel, "works_on_project", project, level)
            if first is not None:
                self._alias(project, self.public_project_names[project], "project_public_name", channel, profile, first)

    def press(self, project):
        if project["client"] is None:
            return
        channel = "press"
        project_id = project["id"]
        level = self._first_level(self.channels[channel]["project_probability"], channel, project_id)
        if level is None:
            return
        rng = _rng(self.seed, "press_members", project_id)
        members = sorted(set(project["members"]) - {project["leader"]})
        count = min(len(members), rng.randint(*self.channels[channel]["member_range"]))
        lead = self._profile(self.employees[project["leader"]], channel, level)
        _record_earliest(self.triples, (lead, "leads_project", project_id), level)
        _record_earliest(self.triples, (project_id, "project_for_client", project["client"]), level)
        self._alias(project_id, project["public_name"], "project_public_name", channel, lead, level)
        for employee_id in sorted(rng.sample(members, count)):
            profile = self._profile(self.employees[employee_id], channel, level)
            _record_earliest(self.triples, (profile, "works_on_project", project_id), level)

    def _graph(self, level):
        triples = {triple for triple, first in self.triples.items() if first <= level}
        profiles = {key for key, (_, _, first) in self.profiles.items() if first <= level}
        used = profiles | {node for head, _, tail in triples for node in (head, tail)}
        frontier = deque(sorted(used))
        while frontier:
            for triple in self.parents[frontier.popleft()]:
                triples.add(triple)
                parent = triple[2]
                if parent not in used:
                    used.add(parent)
                    frontier.append(parent)
        nodes = []
        for key in sorted(used):
            if key in profiles:
                nodes.append({"id": key, "type": "public_person", "key_role": "identified",
                              "label": self.profiles[key][0]})
            else:
                entity = self.entities[key]
                nodes.append({"id": key, "type": entity["type"], "key_role": "value",
                              "label": self.public_project_names.get(key, entity["label"])})
        return {"nodes": nodes, "triples": sorted(triples)}

    def export(self):
        graphs = {name: self._graph(level) for level, name in enumerate(EXPOSURES)}
        identities = [{"pub_id": profile, "employee_id": data[1]} for profile, data in sorted(self.profiles.items())]
        aliases = [{"entity_id": entity, "raw_label": raw, "alias_type": kind, "channel": channel,
                    "profile_id": profile, "first_exposure": EXPOSURES[level]}
                   for (entity, raw, kind, channel, profile), level in sorted(self.aliases.items())]
        return graphs, identities, aliases


def build_public_web(source, plan, geo, seed):
    """Simulate overlapping profiles and export nested exposures with stable node IDs."""
    builder = _PublicGraph(source, plan, geo, seed)
    for person in builder.employees.values():
        builder.professional(person)
        builder.team(person)
        builder.social(person)
        builder.technical(person)
    for person in builder.outsiders:
        builder.professional(person, outside=True)
        builder.social(person)
    for project in builder.projects.values():
        builder.press(project)
    return builder.export()

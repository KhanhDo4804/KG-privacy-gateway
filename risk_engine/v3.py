"""Public-graph scoring and offline rule primitives for simulated-company v3."""
from __future__ import annotations

from collections import defaultdict, deque
from functools import lru_cache
import json
import math

from company_rag.v3_dataset import PLAN, SENSITIVE_RELATIONS
from company_rag.v3_validation import HIERARCHY_RELATIONS
from fb15k_demo.baselines import rank_scores


SINGLE_VALUE = frozenset({"belongs_to_department", "works_at_branch", "hometown", "born_in", "joined_year", "age_band"})
PERSON_ROLES = {"identified", "masked"}
QI_FIELDS = {
    "hometown": ("hometown",),
    "birth_province": ("born_in",),
    "workplace": ("works_at_branch", "works_in_city"),
    "age_band": ("age_band",),
    "school": ("graduated_from",),
    "joined_year": ("joined_year",),
}
MIN_PUBLIC_QI = 3


@lru_cache(maxsize=1)
def branch_cities() -> dict[str, str]:
    plan = json.loads(PLAN.read_bytes())
    return {branch["id"]: branch["city"] for branch in plan["source"]["branches"]}


class AssessmentGraph:
    def __init__(self, release: dict, public_web: dict, hub_fraction: float, sensitive_relations=SENSITIVE_RELATIONS):
        self.nodes = {row["id"]: row for row in release["nodes"]}
        for node in public_web["nodes"]:
            existing = self.nodes.get(node["id"])
            if existing is not None and existing["type"] != node["type"]:
                raise ValueError("ID chuẩn có kiểu khác nhau giữa R và P.")
            self.nodes[node["id"]] = node
        self.triples = sorted(set(map(tuple, release["triples"])) | set(map(tuple, public_web["triples"])))
        self.subjects = sorted(key for key, node in self.nodes.items() if node["key_role"] == "masked" and key.startswith("ANO_"))
        self.candidates = sorted(key for key, node in self.nodes.items() if node["key_role"] == "identified" and key.startswith("PUB_"))
        self.candidate_set = set(self.candidates)
        subject_set = set(self.subjects)
        people = subject_set | self.candidate_set
        self.neighbors = {key: set() for key in self.nodes}
        self.evidence = defaultdict(list)
        self.attributes = defaultdict(lambda: defaultdict(set))
        self.sensitive = defaultdict(lambda: defaultdict(set))
        parents = defaultdict(set)
        for head, relation, tail in self.triples:
            self.neighbors[head].add(tail)
            self.neighbors[tail].add(head)
            self.evidence[head, tail].append((head, relation, tail))
            self.evidence[tail, head].append((head, relation, tail))
            if relation in HIERARCHY_RELATIONS:
                parents[head].add(tail)
            elif head in people and tail not in people:
                destination = self.sensitive if head in subject_set and relation in sensitive_relations else self.attributes
                destination[head][relation].add(tail)
        self.ordered_neighbors = {key: sorted(neighbors) for key, neighbors in self.neighbors.items()}
        self.candidate_neighbors = {key: sorted(neighbors & self.candidate_set)
                                    for key, neighbors in self.neighbors.items()}
        self.degree = {key: len(neighbors) for key, neighbors in self.neighbors.items()}
        self.hub_limit = math.floor(len(people) * hub_fraction)
        self.hubs = {key for key, degree in self.degree.items() if degree > self.hub_limit}

        @lru_cache(maxsize=None)
        def ancestors(node):
            return frozenset({node}).union(*(ancestors(parent) for parent in parents[node]))

        self.ancestors = {key: ancestors(key) for key in self.nodes}
        self.qi_profiles = {person: self._qi_profile(self.attributes[person]) for person in people}
        self.qi_candidates = {candidate: self.qi_profiles[candidate] for candidate in self.candidates
                              if len(self.qi_profiles[candidate]) >= MIN_PUBLIC_QI}
        self._qi_cache = {}

    def _qi_profile(self, attributes):
        profile = {}
        for field, relations in QI_FIELDS.items():
            values = frozenset(self.qi_value(field, value) for relation in relations for value in attributes.get(relation, ()))
            if values:
                profile[field] = values
        return profile

    def qi_value(self, field, value):
        if field == "birth_province":
            return min((node for node in self.ancestors[value] if self.nodes[node]["type"] == "province"), default=value)
        return value

    def qi_compatible(self, field, first, second) -> bool:
        if field == "workplace":
            cities = branch_cities()
            if cities.get(first) == second or cities.get(second) == first:
                return True
        return self.compatible(first, second)

    def compatible(self, first, second) -> bool:
        return first in self.ancestors[second] or second in self.ancestors[first]

    def conflicts(self, target: str, candidate: str) -> list[str]:
        left, right = self.attributes[target], self.attributes[candidate]
        return sorted(relation for relation in SINGLE_VALUE & left.keys() & right.keys()
                      if not any(self.compatible(a, b) for a in left[relation] for b in right[relation]))

    def qi_scores(self, target: str) -> dict[str, float]:
        source = self.qi_profiles[target]
        if len(source) < MIN_PUBLIC_QI:
            return {}
        signature = tuple(source.items())
        if signature not in self._qi_cache:
            self._qi_cache[signature] = {
                candidate: 1.0 for candidate, published in self.qi_candidates.items()
                if published.keys() <= source.keys()
                and all(any(self.qi_compatible(field, staff_value, public_value) for staff_value in source[field])
                        for field, values in published.items() for public_value in values)
            }
        return self._qi_cache[signature]

    def khop_scores(self, target: str, max_k: int) -> list[dict[str, float]]:
        by_depth = [defaultdict(float) for _ in range(max_k + 1)]
        visited = {target}

        def visit(node, depth, weight):
            if depth and node in self.candidate_set:
                by_depth[depth - 1][node] += weight
            if depth == max_k + 1 or (depth and node in self.hubs):
                return
            contribution = weight / self.degree[node] if depth else weight
            if depth == max_k:
                for candidate in self.candidate_neighbors[node]:
                    if candidate not in visited:
                        by_depth[depth][candidate] += contribution
                return
            for next_node in self.ordered_neighbors[node]:
                if next_node not in visited:
                    visited.add(next_node)
                    visit(next_node, depth + 1, contribution)
                    visited.remove(next_node)

        visit(target, 0, 1.0)
        total = defaultdict(float)
        result = []
        for scores in by_depth:
            for candidate, score in scores.items():
                total[candidate] += score
            result.append(dict(total))
        return result

    def shortest(self, target: str, destinations: set[str], k: int, *, informative: bool = False,
                 first_steps: set[str] | None = None) -> list[str]:
        queue = deque([(target, 0)])
        previous = {target: None}
        while queue:
            current, depth = queue.popleft()
            if current in destinations:
                path = []
                while current is not None:
                    path.append(current)
                    current = previous[current]
                return list(reversed(path))
            if depth == k + 1 or (depth and informative and current in self.hubs):
                continue
            for neighbor in self.ordered_neighbors[current]:
                if depth == 0 and first_steps is not None and neighbor not in first_steps:
                    continue
                if neighbor not in previous:
                    previous[neighbor] = current
                    queue.append((neighbor, depth + 1))
        return []

    def examples(self, target: str, destinations: set[str], k: int, maximum: int) -> list[list[str]]:
        # Reverse distances prune branches that cannot reach any destination within the bound.
        distance = dict.fromkeys(destinations, 0)
        queue = deque(sorted(destinations))
        while queue:
            current = queue.popleft()
            steps = distance[current] + 1
            if steps > k + 1:
                continue
            for neighbor in self.ordered_neighbors[current]:
                if neighbor not in distance:
                    distance[neighbor] = steps
                    queue.append(neighbor)
        rows = []

        def visit(path):
            current = path[-1]
            if current in destinations:
                rows.append(path.copy())
            if len(rows) >= maximum or len(path) == k + 2:
                return
            remaining = k + 1 - len(path)
            for neighbor in self.ordered_neighbors[current]:
                if neighbor not in path and distance.get(neighbor, k + 2) <= remaining:
                    path.append(neighbor)
                    visit(path)
                    path.pop()
                    if len(rows) >= maximum:
                        return

        if target in distance and maximum:
            visit([target])
        return rows

    def paper_input(self) -> dict:
        return {"entities": [{**node, "type": "person" if node["key_role"] in PERSON_ROLES else node["type"]}
                             for node in self.nodes.values()], "triples": self.triples,
                "candidates": {"person": self.candidates}}


def rank(scores: dict, candidates: list, *, unique_set: bool = False) -> dict:
    if not candidates:
        return {"prediction": None, "ranking": [], "score_margin": None, "relative_margin": None,
                "top_ties": 0, "scored_candidates": 0}
    result = rank_scores(scores, candidates)
    if unique_set and len(scores) != 1:
        result["prediction"] = None
    return result

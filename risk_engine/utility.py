"""Compare observable release queries against the simulated source graph."""
from collections import Counter, defaultdict
from functools import lru_cache
from itertools import product
import json
from statistics import median

from company_rag.v3_dataset import PLAN, REGULAR_RELATIONS
from company_rag.v3_source import ordinary_facts, sensitive_facts


QUERY_FIELDS = {
    "department": "belongs_to_department", "branch": "works_at_branch", "level": "has_level",
    "skill": "has_skill", "project": "works_on_project", "hometown": "hometown", "age_band": "age_band",
    "salary_band": "salary_band", "medical_condition": "has_medical_condition", "joined_year": "joined_year",
}
QUERY_LABELS = {
    "headcount_by_department": "Nhân sự theo phòng ban",
    "headcount_by_branch_level": "Nhân sự theo chi nhánh và cấp bậc",
    "headcount_by_department_skill": "Nhân sự theo phòng ban và kỹ năng",
    "headcount_by_project": "Nhân sự theo dự án",
    "headcount_by_branch_skill": "Nhân sự theo chi nhánh và kỹ năng",
    "headcount_by_branch_hometown": "Nhân sự theo chi nhánh và quê quán",
    "headcount_by_department_age": "Nhân sự theo phòng ban và nhóm tuổi",
    "headcount_by_branch_salary_band": "Nhân sự theo chi nhánh và nhóm lương",
    "condition_count_by_department_age": "Số ca sức khỏe theo phòng ban và nhóm tuổi",
    "headcount_by_branch_joined_year": "Nhân sự theo chi nhánh và năm vào làm",
}


@lru_cache(maxsize=1)
def business_queries():
    return tuple(json.loads(PLAN.read_bytes())["utility"]["queries"])


def _query_counts(triples, queries):
    facts = defaultdict(lambda: defaultdict(set))
    fields = set(QUERY_FIELDS.values())
    for head, relation, tail in triples:
        if relation in fields:
            facts[head][relation].add(tail)
    return {
        query["id"]: Counter(values for fact in facts.values()
                             for values in product(*(fact[QUERY_FIELDS[field]] for field in query["group_by"])))
        for query in queries
    }


def utility(release: dict, source: dict, identities: list[dict], plan: dict, changes: dict | None = None) -> dict:
    employees = source["employees"]
    ordinary = {triple for employee in employees for triple in ordinary_facts(employee)}
    original = ordinary | {triple for employee in employees for triple in sensitive_facts(employee)}
    lookup = {identity["masked_key"]: identity["employee_id"] for identity in identities}
    observed = {tuple(triple) for triple in release["triples"]}
    decoded = {(lookup.get(head, head), relation, lookup.get(tail, tail)) for head, relation, tail in observed
               if relation in REGULAR_RELATIONS}
    exact = len(ordinary & decoded)
    queries = plan["utility"]["queries"]
    expected = _query_counts(original, queries)
    actual = _query_counts(observed, queries)
    summaries, all_errors = [], []
    for query in queries:
        query_id = query["id"]
        base, current = expected[query_id], actual[query_id]
        errors = [abs(current[key] - count) / count for key, count in base.items()]
        extra = sum(count for key, count in current.items() if key not in base)
        all_errors.extend(errors)
        summaries.append({"query": query_id, "source_cells": len(base), "release_cells": len(current),
                          "median_relative_error": median(errors) if errors else None,
                          "max_relative_error": max(errors, default=None), "zero_source_absolute_error": extra})
    return {"ordinary_facts": len(ordinary), "exact_ordinary_facts": exact,
            "retained_ordinary_fraction": exact / len(ordinary) if ordinary else 0.0,
            "median_relative_error": median(all_errors) if all_errors else None,
            "queries": summaries,
            "changes": changes or dict.fromkeys(("relabel", "generalize", "rekey", "suppress"), 0)}

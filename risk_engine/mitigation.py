"""Propose and apply mitigation inside the offline evaluator."""
from collections import Counter, defaultdict
from hashlib import sha256

from company_rag.v3_dataset import REGULAR_RELATIONS
from .experiment import truths
from .v3 import AssessmentGraph


STRATEGIES = {
    "relabel": "Sửa nhãn gán nhầm",
    "generalize": "Tổng quát hóa anchor",
    "rekey": "Tách khóa thực thể dùng chung",
    "suppress": "Lược bỏ anchor hiếm",
}
REASONS = {
    "relabel": "Loại quan hệ được gán nhãn nhầm để khôi phục phạm vi chia sẻ của L2.",
    "generalize": "Thay ID chi tiết bằng ID cấp cao hơn để giảm khả năng phân biệt.",
    "rekey": "Tách ID anchor dùng chung, giữ nguyên kết nối nội bộ bằng ID riêng của bản phát hành.",
    "suppress": "Bỏ anchor hiếm nhất trong các fact thường của hồ sơ cần rà soát.",
}
PARENT_BY_RELATION = {"born_in": "commune_in_province", "member_of_team": "team_in_department",
                      "has_skill": "skill_in_group"}


def apply_changes(release, changes, additional_nodes=()):
    facts = set(map(tuple, release["triples"]))
    remove = {tuple(change["before"]) for change in changes if change["before"] is not None}
    if not remove <= facts:
        raise ValueError("Đề xuất có fact không thuộc phiên bản đang duyệt.")
    result = (facts - remove) | {tuple(change["after"]) for change in changes if change["after"] is not None}
    used = {node for head, _, tail in result for node in (head, tail)}
    nodes = {node["id"]: node for node in [*release["nodes"], *additional_nodes]}
    return {"nodes": [nodes[node_id] for node_id in sorted(used)], "triples": sorted(result)}


def apply_policy(release, labels):
    withheld = {relation for relation in REGULAR_RELATIONS if labels[relation] == "sensitive"}
    return apply_changes(release, [{"before": fact, "after": None}
                                   for fact in release["triples"] if fact[1] in withheld])


def _rekey(release, public, graph, scope, review, labels):
    public_nodes = {node["id"] for node in public["nodes"]}
    selected = sorted({tail for head, relation, tail in release["triples"]
                       if head in review and tail in public_nodes and labels.get(relation) == "regular"
                       and graph.nodes[tail]["key_role"] == "value"})
    context = f'{scope["level"]}/{scope["exposure"]}'
    keys = {node: "REKEY_" + sha256(f"{context}/{node}".encode()).hexdigest()[:20].upper()
            for node in selected}
    if len(set(keys.values())) != len(keys) or set(keys.values()) & graph.nodes.keys():
        raise ValueError("ID tách khóa trùng với ID hiện có.")
    nodes = {value: {**graph.nodes[node], "id": value, "label": value} for node, value in keys.items()}
    changes = {(head, relation, tail): {"before": (head, relation, tail),
                                       "after": (keys.get(head, head), relation, keys.get(tail, tail))}
               for head, relation, tail in release["triples"] if head in keys or tail in keys}
    return changes, nodes


def propose(data, release, public, scope, strategy, labels, release_ids):
    policy = data["policy/policy.json"]
    graph = AssessmentGraph(release, public, policy["hub_fraction"])
    true_ids = truths(graph, release_ids, data["evaluation/public_identity.json"])
    review = {target for target in graph.subjects
              if (graph.shortest(target, true_ids[target], scope["k"]) or
                  0 < len(graph.qi_scores(target)) < policy["release_gate"]["minimum_anonymity_size"])}
    added_nodes = {}
    changes = {}
    existing = set(map(tuple, release["triples"]))
    if strategy == "relabel":
        errors = {row["relation"] for row in data["evaluation/label_errors.json"] if row["corpus"] == scope["level"]}
        if not errors:
            raise ValueError("Sửa nhãn chỉ áp dụng cho corpus mô phỏng lỗi gán nhãn.")
        changes = {fact: {"before": fact, "after": None} for fact in existing if fact[1] in errors}
    elif strategy == "rekey":
        changes, added_nodes = _rekey(release, public, graph, scope, review, labels)
    else:
        parent = {(head, relation): tail for head, relation, tail in release["triples"]
                  if relation in PARENT_BY_RELATION.values()}
        by_target = defaultdict(list)
        for head, relation, tail in release['triples']:
            if head in review and graph.nodes[tail]["key_role"] == "value" and labels.get(relation) == "regular":
                by_target[head].append((head, relation, tail))
        for target in sorted(by_target):
            eligible = sorted(by_target[target], key=lambda fact: (graph.degree[fact[2]], fact))
            if strategy == "suppress":
                eligible = eligible[:1]
            for fact in eligible:
                head, relation, tail = fact
                if strategy == "suppress":
                    after = None
                else:
                    replacement = parent.get((tail, PARENT_BY_RELATION.get(relation)))
                    if relation == "joined_year" and tail.startswith("YEAR_") and tail[5:].isdigit():
                        start = int(tail[5:]) // 5 * 5
                        replacement = f"YEAR_RANGE_{start}_{start + 4}"
                        added_nodes[replacement] = {"id": replacement, "label": replacement, "type": "year", "key_role": "value"}
                    if replacement is None:
                        continue
                    after = (head, relation, replacement)
                changes[fact] = {"before": fact, "after": after}
    rows = [changes[key] for key in sorted(changes)]
    summary = Counter(row["before"][1] for row in rows)
    return {"changes": rows, "nodes": list(added_nodes.values()), "strategy": strategy,
            "summary": [{"relation": relation, "count": count, "reason": REASONS[strategy]}
                        for relation, count in sorted(summary.items())]}


def release_gate(metrics, rows, policy):
    thresholds = policy["release_gate"]
    minimum_size = min((entry["anonymity_size"] for entry in rows), default=0)
    utility = metrics["utility"]
    values = {
        "informative": metrics["violations"]["informative"]["count"],
        "anonymity": minimum_size,
        "retained": utility["retained_ordinary_fraction"],
        "relative_error": utility["median_relative_error"],
    }
    checks = {
        "informative": values["informative"] <= thresholds["max_informative_violations"],
        "anonymity": values["anonymity"] >= thresholds["minimum_anonymity_size"],
        "retained": values["retained"] >= thresholds["minimum_retained_ordinary_fraction"],
        "relative_error": values["relative_error"] is not None and values["relative_error"] <= thresholds["max_median_relative_error"],
    }
    return {"passed": all(checks.values()), "checks": checks, "observed": values, "thresholds": thresholds}

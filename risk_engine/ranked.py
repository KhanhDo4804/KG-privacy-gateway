"""Prepare a concrete release change from a ranked R8 option or greedy sequence."""
from collections import Counter

from .ablation import (DEFAULT_RARE_DEGREE, apply_intervention, evaluate, greedy, interventions,
                       rank_proposals, release_diff, required_relations)
from .experiment import CACHE_ROOT
from .mitigation import REASONS
from .risk_sources import read_sources


def analysis_for(state, data):
    config, scope = state["configuration"], state["graph"]
    if scope.get("version") or scope["k"] != 2:
        return None
    summary = read_sources(CACHE_ROOT, config["seed"], config["input_sha256"], scope["level"], scope["exposure"])
    if summary is None:
        return None
    queries = data["plan.json"]["utility"]["queries"]
    selected = config.get("purpose_queries", [query["id"] for query in queries])
    summary["proposals"] = rank_proposals(summary["ablation"], required_relations(queries, selected))
    return summary


def plan_ranked(state, data, release, public, identities, analysis):
    request, scope, config = state["proposal"], state["graph"], state["configuration"]
    if analysis is None or request["analysis_sha256"] != analysis["analysis_sha256"]:
        raise ValueError("Đề xuất đã cũ. Cần chạy lại phân tích cho đúng phiên bản.")
    options = {option.id: option for option in interventions(release, scope["level"], data["evaluation/label_errors.json"])}
    ranked = []
    for row in analysis["proposals"]:
        option = options.get(row["id"])
        if option is not None and (option.strategy, option.relation) == (row["strategy"], row["relation"]):
            ranked.append(row)
    policy = data["policy/policy.json"]
    rare_degree = policy.get("rare_anchor_max_degree", DEFAULT_RARE_DEGREE)

    def evaluation(changed):
        return evaluate(changed, public, data=data, identities=identities, seed=config["seed"],
                        level=scope["level"], exposure=scope["exposure"], policy=policy)

    if request["strategy"] == "greedy":
        revised, selected, stop = greedy(release, public, state["audit"]["metrics"], ranked, evaluation, policy,
                                         rare_degree=rare_degree)
        changes, new_nodes = release_diff(release, revised)
        strategy, reason = "greedy", "Tổng hợp thay đổi từ chuỗi can thiệp làm giảm số vi phạm informative."
    else:
        selected = [request["choice"]]
        if selected[0] not in {row["id"] for row in ranked}:
            raise ValueError("Phương án đã chọn không còn phù hợp với mục đích chia sẻ.")
        option = options[selected[0]]
        strategy, reason = option.strategy, REASONS[option.strategy]
        if strategy == "suppress" and option.relation is not None:
            reason = "Bỏ quan hệ ngoài các truy vấn nghiệp vụ đã chọn."
        revised, changes = apply_intervention(release, public, option, rare_degree=rare_degree)
        original = {node["id"] for node in release["nodes"]}
        new_nodes = [node for node in revised["nodes"] if node["id"] not in original]
        stop = "single"
    counts = Counter((row["before"] or row["after"])[1] for row in changes)
    return {"strategy": strategy, "changes": changes, "nodes": new_nodes, "selected": selected, "stop": stop,
            "summary": [{"relation": relation, "count": count, "reason": reason}
                        for relation, count in sorted(counts.items())]}

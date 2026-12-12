"""Evidence for one `ANO_` key of a Gateway run: admin portal only (trusted zone).

This is the agreed exception to "bảng ánh xạ không đưa ra API web" (AGENTS.md): the admin sees, for one key at a
time, which released values it shares with the top candidates of the strongest structural method, the correct
candidate and the nine method scores. Candidates are shown by employee code (`NV…`) only: never names, never
`PUB_` or `SRC_` identifiers. Public profiles of outsiders are shown as such.

The scores are recomputed with exactly the functions the audit used (`predict_subject` on the same graph, seed
and control label), so the strongest method's top-1 here matches the run's list of exposed keys. A score or
margin is not a probability; a shared value does not prove two nodes are one person.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

from fb15k_demo.baselines import CONTROLS, METHODS, STRUCTURAL, rank_scores

from .deal import LEVEL
from .experiment import truths
from .export_gateway import ORDINARY, SENSITIVE, GatewayInputs, relabel
from .full_mask_auditoring import generalize
from .full_mask_ladder import drop_rare_values
from .gateway_audit import Settings, _admin_side, _labels, two_key_case
from .scoring import build_structures, predict_subject
from .v3 import AssessmentGraph

TOP = 5
MAX_VALUES = 12
RANDOM = ("random_global", "random_2hop")
OUTSIDER = "Người ngoài công ty"


@dataclass
class PeopleIndex:
    """Scoring structures of one release, ready to explain any of its `ANO_` keys."""
    kind: str
    structures: dict
    seed: int
    control_label: str
    subject_type: str
    gold: dict[str, set[str]]
    owner: dict[str, str | None]
    node_type: dict[str, str]
    sensitive: dict[str, list[tuple[str, str]]]
    relations: dict[tuple[str, str], list[str]] = field(default_factory=dict)

    def label(self, candidate: str) -> str:
        if self.kind == "nhay_cam":
            return candidate
        code = self.owner.get(candidate)
        return f"Hồ sơ công khai của {code}" if code else OUTSIDER

    def person(self, target: str, strongest: str) -> dict:
        if target not in self.gold:
            raise KeyError(target)
        methods, scores = predict_subject(self.structures, target, self.subject_type, self.seed, self.control_label)
        gold = self.gold[target]
        pool = self.structures["all_ind_nodes"]
        rows = [self._method_row(name, methods[name], scores.get(name), gold) for name in METHODS]
        return {"target": target, "strongest": strongest,
                "exposed": methods[strongest]["prediction"] in gold,
                "candidates": len(pool),
                "graph": self._graph(target, scores[strongest], gold),
                "methods": rows}

    def _truth_rank(self, scores: dict, gold: set[str]) -> dict:
        """Rank of the correct candidate (best of its profiles): 1 + candidates scored strictly higher."""
        best = max((scores.get(candidate, 0.0) for candidate in gold), default=0.0)
        if best <= 0:
            return {"rank": None, "score": 0.0, "tied": None}
        better = sum(value > best for value in scores.values())
        tied = sum(value == best for candidate, value in scores.items() if candidate not in gold)
        return {"rank": 1 + better, "score": best, "tied": tied}

    def _method_row(self, name: str, result: dict, scores: dict | None, gold: set[str]) -> dict:
        prediction = result["prediction"]
        row = {"method": name, "family": "control" if name in CONTROLS else "structural",
               "hit": prediction is not None and prediction in gold,
               "prediction": self.label(prediction) if prediction is not None else None}
        if name in RANDOM:
            return {**row, "population": result["population"], "top1": None, "score": None, "margin": None,
                    "ties": None, "truth": None}
        ranking = [item for item in result["ranking"] if item["score"] > 0]
        top = ranking[0] if ranking else None
        return {**row, "population": None, "top1": self.label(top["candidate"]) if top else None,
                "score": top["score"] if top else None, "margin": result["score_margin"] if top else None,
                "ties": result["top_ties"] if top else None, "truth": self._truth_rank(scores or {}, gold)}

    def _graph(self, target: str, scores: dict, gold: set[str]) -> dict:
        neighbors = self.structures["neighbors"]
        pool = self.structures["all_ind_nodes"]
        ranked = rank_scores(scores, pool, top_k=TOP)["ranking"]
        shown = [item["candidate"] for item in ranked if item["score"] > 0]
        truth = self._truth_rank(scores, gold)
        outside = [candidate for candidate in sorted(gold, key=lambda c: (-scores.get(c, 0.0), c)) if candidate not in shown][:1]
        own = neighbors.get(target, set())
        sensitive_values = {value for _, value in self.sensitive.get(target, [])}
        linked = defaultdict(set)
        for candidate in shown + outside:
            for value in own & neighbors.get(candidate, set()):
                if value not in sensitive_values:
                    linked[value].add(candidate)
        degree = self.structures["degree"]
        values = sorted(linked, key=lambda value: (-len(linked[value]), degree.get(value, 0), value))
        kept = values[:MAX_VALUES]
        index = {value: position for position, value in enumerate(kept)}
        candidates = []
        for position, candidate in enumerate(shown + outside):
            candidates.append({
                "label": self.label(candidate), "score": scores.get(candidate, 0.0),
                "rank": position + 1 if candidate in shown else truth["rank"],
                "in_top": candidate in shown, "truth": candidate in gold,
                "links": sorted(index[value] for value in linked if candidate in linked[value] and value in index)})
        return {
            "target": target,
            "sensitive": [{"relation": relation, "value": value} for relation, value in self.sensitive.get(target, [])],
            "values": [{"id": value, "type": self.node_type.get(value, ""), "degree": degree.get(value, 0),
                        "relations": self.relations.get((target, value), [])} for value in kept],
            "more_values": len(values) - len(kept),
            "own_values": len(own - sensitive_values),
            "candidates": candidates,
        }


def _relations(triples, targets) -> dict[tuple[str, str], list[str]]:
    found = defaultdict(set)
    for head, relation, tail in triples:
        if head in targets:
            found[head, tail].add(relation)
        if tail in targets:
            found[tail, head].add(relation)
    return {key: sorted(value) for key, value in found.items()}


def two_key_index(inputs: GatewayInputs, release: dict) -> PeopleIndex:
    case = two_key_case(inputs)
    nodes = {node["id"]: node for node in release["nodes"]}
    pool = sorted(key for key, node in nodes.items() if node["type"] == "employee" and node["key_role"] == "identified")
    structures = build_structures({"entities": release["nodes"], "triples": release["triples"],
                                   "candidates": {"employee": pool}})["employee"]
    gold = {row["masked_key"]: {row["identified_key"]} for row in case.base.identities}
    sensitive_relations = _labels(inputs, SENSITIVE)
    sensitive = defaultdict(list)
    for head, relation, tail in release["triples"]:
        if relation in sensitive_relations and head in gold:
            sensitive[head].append((relation, tail))
    return PeopleIndex("nhay_cam", structures, inputs.seed, inputs.corpus, "employee", gold, {},
                       {key: node["type"] for key, node in nodes.items()}, dict(sensitive),
                       _relations(release["triples"], set(gold)))


def full_index(inputs: GatewayInputs, release: dict, settings: Settings, step: str) -> PeopleIndex:
    side = _admin_side(inputs.seed)
    policy = side["policy/policy.json"]
    sensitive_relations = {relation for relation, label in policy["relation_labels"].items() if label == "sensitive"}
    graph = AssessmentGraph(release, side[f"public_web/{settings.exposure}.json"], policy["hub_fraction"],
                            sensitive_relations)
    identities = [{"employee_id": code, "masked_key": key} for key, code in sorted(inputs.mapping.items())]
    public_ids = side["evaluation/public_identity.json"]
    gold = truths(graph, identities, public_ids)
    structures = build_structures(graph.paper_input())["person"]
    owner = {row["pub_id"]: row["employee_id"] for row in public_ids}
    sensitive = {target: sorted((relation, value) for relation, values in graph.sensitive[target].items()
                                for value in values) for target in graph.subjects}
    return PeopleIndex("che_het", structures, inputs.seed, f"{LEVEL}:ladder:{step}:{settings.exposure}", "person",
                       gold, owner, {key: node["type"] for key, node in graph.nodes.items()}, sensitive,
                       _relations(release["triples"], set(graph.subjects)))


def people_index(inputs: GatewayInputs, settings: Settings, stage: str, steps: list[str] | None = None) -> PeopleIndex:
    """Index of the audited draft (`audit`) or of the draft after Fix (`fix`, rebuilt deterministically)."""
    if inputs.kind == "nhay_cam":
        release = inputs.release
        if stage == "fix":
            release = relabel(inputs.release, inputs.mapping, _labels(inputs, ORDINARY))
        return two_key_index(inputs, release)
    release, step = inputs.release, "original"
    if stage == "fix":
        release, _ = generalize(inputs.release)
        step = "generalize"
        if steps and steps[-1] == "rare_values":
            release, _ = drop_rare_values(release, _admin_side(inputs.seed)[f"public_web/{settings.exposure}.json"])
            step = "rare_values"
    return full_index(inputs, release, settings, step)


__all__ = ["PeopleIndex", "people_index", "STRUCTURAL"]

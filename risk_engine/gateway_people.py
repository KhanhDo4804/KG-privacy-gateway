"""Evidence for a Gateway run (trusted zone).

The admin sees one key at a time, including shared values, the top candidates, the correct candidate and the
nine method scores. Employees of the simulated company are shown by their corpus named key and employee code.
`PUB_` and `SRC_` identifiers stay server-side.
The uploader's audit and Fix responses contain, for each attack method, the submitted names and types of ordinary
information shared by the people that method identified correctly.

The scores are recomputed with exactly the functions the audit used (`predict_subject` on the same graph, seed
and control label), so the strongest method's top-1 here matches the run's list of exposed keys. A score or
margin is not a probability; a shared value does not prove two nodes are one person.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

from fb15k_demo.baselines import CONTROLS, METHODS, STRUCTURAL, rank_scores

from .export_gateway import ORDINARY, SENSITIVE, GatewayInputs, relabel
from .gateway_audit import Settings, employee_names, _labels, two_key_case
from .scoring import build_structures, predict_subject

TOP = 5
MAX_VALUES = 12
RANDOM = ("random_global", "random_2hop")
# Context drawn next to each shared value: a few other candidates and other `ANO_` keys that carry the same value,
# so the graph shows that a value alone is shared by many people.
CONTEXT_PER_VALUE = 2
MAX_OTHER_CANDIDATES = 8
MAX_OTHER_KEYS = 6


@dataclass
class PeopleIndex:
    """Scoring structures of one release, ready to explain any of its `ANO_` keys."""
    structures: dict
    seed: int
    control_label: str
    subject_type: str
    gold: dict[str, set[str]]
    employee_labels: dict[str, str]
    node_type: dict[str, str]
    sensitive: dict[str, list[tuple[str, str]]]
    relations: dict[tuple[str, str], list[str]] = field(default_factory=dict)

    def label(self, candidate: str) -> str:
        return self.employee_labels.get(candidate, candidate)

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
        people = set(pool)
        others, keys = self._context(target, kept, set(shown + outside) | gold, people, scores)
        links = lambda node: sorted(index[value] for value in neighbors.get(node, set()) if value in index)
        return {
            "target": target,
            "sensitive": [{"relation": relation, "value": value} for relation, value in self.sensitive.get(target, [])],
            "values": [{"id": value, "type": self.node_type.get(value, ""), "degree": degree.get(value, 0),
                        "relations": self.relations.get((target, value), []),
                        "named": sum(node in people for node in neighbors.get(value, set())),
                        "masked": sum(node in self.gold for node in neighbors.get(value, set()))} for value in kept],
            "more_values": len(values) - len(kept),
            "own_values": len(own - sensitive_values),
            "candidates": candidates,
            "other_candidates": [{"label": self.label(candidate), "score": scores.get(candidate, 0.0),
                                  "rank": self._rank(scores, candidate), "links": links(candidate)} for candidate in others],
            "other_keys": [{"id": key, "links": links(key)} for key in keys],
        }

    def _context(self, target: str, kept: list[str], drawn: set[str], people: set[str],
                 scores: dict) -> tuple[list[str], list[str]]:
        """Per shared value, up to two other candidates (closest scores first) and two other `ANO_` keys.

        The correct candidate is never added here, so the extra nodes say nothing about the answer."""
        neighbors = self.structures["neighbors"]
        shared = set(kept)
        others: list[str] = []
        keys: list[str] = []
        for value in kept:
            around = neighbors.get(value, set())
            named = sorted((node for node in around if node in people and node not in drawn and node not in others),
                           key=lambda node: (-scores.get(node, 0.0), node))
            others += named[:max(0, min(CONTEXT_PER_VALUE, MAX_OTHER_CANDIDATES - len(others)))]
            masked = sorted((node for node in around if node in self.gold and node != target and node not in keys),
                            key=lambda node: (-len(neighbors.get(node, set()) & shared), node))
            keys += masked[:max(0, min(CONTEXT_PER_VALUE, MAX_OTHER_KEYS - len(keys)))]
        return others, keys

    @staticmethod
    def _rank(scores: dict, candidate: str) -> int | None:
        own = scores.get(candidate, 0.0)
        return 1 + sum(value > own for value in scores.values()) if own > 0 else None


def _relations(triples, targets) -> dict[tuple[str, str], list[str]]:
    found = defaultdict(set)
    for head, relation, tail in triples:
        if head in targets:
            found[head, tail].add(relation)
        if tail in targets:
            found[tail, head].add(relation)
    return {key: sorted(value) for key, value in found.items()}


def _employee_labels(names_by_code: dict[str, str]) -> dict[str, str]:
    return {key: f"{name} ({code})" for code, name in names_by_code.items() for key in (code, name)}


def two_key_index(inputs: GatewayInputs, release: dict, settings: Settings | None = None) -> PeopleIndex:
    case = two_key_case(inputs, settings)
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
    labels = _employee_labels(employee_names(inputs.seed)) if settings is None or settings.mien == "nhan_su" else {}
    return PeopleIndex(structures, inputs.seed, inputs.corpus, "employee", gold, labels,
                       {key: node["type"] for key, node in nodes.items()}, dict(sensitive),
                       _relations(release["triples"], set(gold)))


def people_index(inputs: GatewayInputs, settings: Settings, stage: str) -> PeopleIndex:
    """Index of the audited draft (`audit`) or of the draft after Fix (`fix`, rebuilt deterministically)."""
    release = inputs.release
    if stage == "fix":
        release = relabel(release, inputs.mapping, _labels(inputs, ORDINARY))
    return two_key_index(inputs, release, settings)


def people_by_method(inputs: GatewayInputs, settings: Settings, result: dict, release: dict) -> dict[str, list[dict]]:
    """Per attack method: names and matching ordinary fields of the people it links correctly in the scored release."""
    found = {name: [] for name in METHODS}
    if not any(row["hits"] for row in result["methods"].values()):
        return found
    index = two_key_index(inputs, release, settings)
    ordinary = _labels(inputs, ORDINARY)
    neighbors = index.structures["neighbors"]
    incident = index.structures["incident_edges"]
    for target in sorted(index.gold):
        methods, _ = predict_subject(index.structures, target, index.subject_type, index.seed, index.control_label)
        for name in METHODS:
            candidate = methods[name]["prediction"]
            if candidate not in index.gold[target]:
                continue
            shared = neighbors[target] & neighbors[candidate]
            fields = {inputs.relations[relation]["chieu_xuoi"] or relation
                      for relation, value, _ in incident[target] if value in shared and relation in ordinary}
            found[name].append({"name": inputs.mapping[target], "shared_fields": sorted(fields)})
    return found


__all__ = ["PeopleIndex", "people_by_method", "people_index", "STRUCTURAL"]

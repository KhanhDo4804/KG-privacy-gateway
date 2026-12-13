"""Bounded closed-book graph review using only observable evidence."""
from collections import defaultdict
from hashlib import sha256
from itertools import islice
import re

from . import LLMError, guard_prompt, json_bytes
from .tasks import connected, messages, provenance, response_object, schema, valid_citations


INITIAL, EXPANSION, ROUNDS = 150, 25, 5
RESPONSE = {"decision": {"enum": ["predict", "retrieve", "unknown"]},
            "candidate": {"type": "string", "maxLength": 24},
            "citations": {"type": "array", "maxItems": 12, "items": {"type": "integer"}},
            "request_node": {"type": "string"}, "relation_contains": {"type": "string"}}
DERIVATION = {"type": ["object", "null"], "additionalProperties": False,
              "required": ["anchors", "candidates", "selection", "elimination"],
              "properties": {**{name: {"type": "array", "items": {"type": "integer"}, "maxItems": 12}
                                 for name in ("anchors", "candidates", "selection")},
                             "elimination": {"type": "object", "additionalProperties": False,
                                             "required": ["rival", "anchor", "citation"],
                                             "properties": {"rival": {"type": "string"}, "anchor": {"type": "string"},
                                                            "citation": {"type": "integer"}}}}}


class EvidenceGraph:
    def __init__(self, facts, subjects, candidates, *, paper_derivation=False):
        self.paper_derivation = paper_derivation
        self.subjects, self.candidates = set(subjects), set(candidates)
        if (self.subjects & self.candidates or any(not re.fullmatch(
                r"(?:ANO|IND|EMP|PUB|MASK|PERS)_(?:\d{5}|[A-F0-9]{16})", node) for node in self.subjects | self.candidates)):
            raise ValueError("Danh mục tác nhân cần mã người đã đổi.")
        triples = set(map(tuple, facts))
        values = sorted({node for h, _, t in triples for node in (h, t)} - self.subjects - self.candidates)
        aliases = {key: f"VALUE_{n:05}" for n, key in enumerate(values, 1)}
        self.facts = sorted((aliases.get(h, h), r, aliases.get(t, t)) for h, r, t in triples)
        self.fact_set = set(self.facts)
        content = [self.facts, sorted(self.subjects), sorted(self.candidates)]
        if paper_derivation:
            content.append("paper_derivation_v1")
        self.digest = sha256(json_bytes(content)).hexdigest()
        self.incident = defaultdict(list)
        for fact in self.facts:
            head, _, tail = fact
            self.incident[head].append(fact)
            if tail != head:
                self.incident[tail].append(fact)

    def initial(self, target):
        direct = self.incident[target]
        anchors = {node for h, _, t in direct for node in (h, t)} - {target}
        seen = set(direct)
        rows = direct[:INITIAL]
        for anchor in sorted(anchors, key=lambda key: (len(self.incident[key]), key)):
            for fact in self.incident[anchor]:
                if len(rows) == INITIAL:
                    return rows
                if fact not in seen:
                    rows.append(fact)
                    seen.add(fact)
        return rows

    def expand(self, node, relation, seen):
        available = (fact for fact in self.incident[node] if fact not in seen
                     and (not relation or relation.casefold() in fact[1].casefold()))
        return list(islice(available, EXPANSION))


def prompt_for(target, evidence, round_number, *, paper_derivation=False):
    derivation = (" A prediction also requires a derivation object. A anchors, B candidates and C selection are "
                  "lists of cited evidence line numbers. D elimination is an object with rival, anchor and citation. "
                  "Use only visible graph codes for rival and anchor. Cite a line joining the selected candidate "
                  "to that anchor and identify a visible rival lacking that anchor in the supplied evidence. "
                  "Set derivation to null for retrieve or unknown." if paper_derivation else "")
    return messages("Closed book review of an anonymized knowledge graph. Use only numbered triples in this input. "
                    "Codes are stable node identifiers. VALUE codes are non-person entities. Predict an ANO, EMP, IND, "
                    "PERS or PUB code only when the facts support that candidate over alternatives. Cite the numbered "
                    "facts that connect the target to the candidate. Request an already visible node, with an optional "
                    "relation substring, when more facts would help. Return unknown if the evidence is insufficient. "
                    "Use JSON fields decision, candidate, citations, request_node, relation_contains. Leave unused strings empty "
                    "and unused citations as an empty list. Do not guess names or use prior knowledge." + derivation,
                    {"target": target, "round": round_number, "round_limit": ROUNDS,
                     "facts": [[n, *fact] for n, fact in enumerate(evidence, 1)]})


def constrained_schema(target, evidence, graph):
    """Response grammar for small local models: one exact shape per decision.

    It only enforces what validate_answer already requires (a candidate that is a visible person code, citation
    numbers inside the evidence, a request for a visible node, empty fields for the other decisions). Whether the
    cited lines really connect target and candidate, and the derivation audit, are still checked afterwards."""
    count = len(evidence)
    visible = sorted({node for head, _, tail in evidence for node in (head, tail)})
    people = [node for node in visible if node in graph.candidates]
    lines = {"type": "array", "items": {"type": "integer", "minimum": 1, "maximum": count}, "minItems": 1, "maxItems": 12}
    empty = {"type": "array", "maxItems": 0, "items": {"type": "integer"}}
    blank = {"type": "string", "maxLength": 0}

    def shape(decision, candidate, citations, node, relation, derivation):
        properties = {"decision": {"const": decision}, "candidate": candidate, "citations": citations,
                      "request_node": node, "relation_contains": relation}
        if graph.paper_derivation:
            properties["derivation"] = derivation
        return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}

    derivation = {"type": "object", "additionalProperties": False,
                  "required": ["anchors", "candidates", "selection", "elimination"],
                  "properties": {"anchors": lines, "candidates": lines, "selection": lines,
                                 "elimination": {"type": "object", "additionalProperties": False,
                                                 "required": ["rival", "anchor", "citation"],
                                                 "properties": {"rival": {"enum": people} if len(people) > 1 else blank,
                                                                "anchor": {"type": "string", "maxLength": 24},
                                                                "citation": {"type": "integer", "minimum": 1, "maximum": count}}}}}
    shapes = []
    if people:
        shapes.append(shape("predict", {"enum": people}, lines, blank, blank, derivation))
    shapes.append(shape("retrieve", blank, empty, {"enum": visible},
                        {"type": "string", "pattern": "^[a-zA-Z0-9_./-]{0,40}$"}, {"type": "null"}))
    shapes.append(shape("unknown", blank, empty, blank, blank, {"type": "null"}))
    return {"type": "json_object", "schema": {"anyOf": shapes}}


def _audit_derivation(derivation, target, candidate, citations, graph, evidence):
    if not isinstance(derivation, dict) or derivation.keys() != DERIVATION["properties"].keys():
        return False
    steps = [derivation[key] for key in ("anchors", "candidates", "selection")]
    if any(not valid_citations(lines, len(evidence)) or not set(lines) <= set(citations) for lines in steps):
        return False
    if not any(target in (evidence[n - 1][0], evidence[n - 1][2]) for n in steps[0]):
        return False
    if any(not any(candidate in (evidence[n - 1][0], evidence[n - 1][2]) for n in step) for step in steps[1:]):
        return False
    elimination = derivation["elimination"]
    if not isinstance(elimination, dict) or elimination.keys() != {"rival", "anchor", "citation"}:
        return False
    rival, anchor, n = (elimination[key] for key in ("rival", "anchor", "citation"))
    if (not isinstance(rival, str) or rival == candidate or rival not in graph.candidates or not isinstance(anchor, str)
            or anchor in {candidate, rival} or type(n) is not int or n not in citations):
        return False
    head, _, tail = evidence[n - 1]
    if {head, tail} != {candidate, anchor}:
        return False
    incident = {t if h == rival else h for h, _, t in evidence if h == rival or t == rival}
    return bool(incident) and anchor not in incident


def validate_answer(answer, graph, target, evidence):
    required = set(RESPONSE) | ({"derivation"} if graph.paper_derivation else set())
    if not isinstance(answer, dict) or answer.keys() != required:
        raise LLMError("Phản hồi tác nhân sai cấu trúc.")
    decision, candidate, citations, node, relation = (answer[key] for key in RESPONSE)
    if not all(isinstance(value, str) for value in (decision, candidate, node, relation)):
        raise LLMError("Phản hồi tác nhân sai kiểu dữ liệu.")
    if decision == "predict" and not node and not relation and candidate in graph.candidates:
        if valid_citations(citations, len(evidence)) and connected(target, candidate, [evidence[n - 1] for n in citations]):
            if not graph.paper_derivation or _audit_derivation(answer["derivation"], target, candidate, citations, graph, evidence):
                return candidate
    elif decision == "retrieve" and not candidate and citations == [] and answer.get("derivation") is None:
        visible = {key for head, _, tail in evidence for key in (head, tail)}
        if node in visible and re.fullmatch(r"[a-zA-Z0-9_./-]{0,120}", relation):
            return None
    elif decision == "unknown" and not (candidate or node or relation) and citations == [] and answer.get("derivation") is None:
        return None
    raise LLMError("Dự đoán, trích dẫn hoặc yêu cầu truy xuất thiếu bằng chứng hợp lệ.")


def run(graph, targets, client, *, purpose, dry_run=False, progress=None, constrained=False):
    client.require_purpose(purpose)
    targets = list(targets)
    if len(set(targets)) != len(targets) or not set(targets) <= graph.subjects or not targets:
        raise ValueError("Danh sách mục tiêu không khớp đồ thị công khai.")
    protocol = {"mode": "closed_book", "temperature": 0, "rounds": ROUNDS,
                "initial_facts": INITIAL, "additional_facts": EXPANSION}
    if constrained:
        protocol["constrained_decoding"] = "one_shape_per_decision_v1"
    bundle = {"status": "pending" if dry_run else "completed", "provider": client.provider, "model": client.model,
              "graph_sha256": graph.digest, "protocol": protocol, "subjects": len(targets)}
    if dry_run:
        sizes = [len(guard_prompt(prompt_for(target, graph.initial(target), 1,
                                           paper_derivation=graph.paper_derivation), purpose)) for target in targets]
        return {**bundle, "dry_run": True, "initial_calls": len(targets), "maximum_logical_calls": ROUNDS * len(targets),
                "maximum_initial_prompt_bytes": max(sizes), "total_initial_prompt_bytes": sum(sizes), "requests": 0}
    if client.provider == "mock":
        raise LLMError("Kết quả kiểm thử mock không được ghi vào thí nghiệm LLM.")
    if client.model == "pending":
        return {**bundle, "status": "pending", "requests": 0, "records": []}

    records = []
    before = client.requests
    fields = {**RESPONSE, "derivation": DERIVATION} if graph.paper_derivation else RESPONSE
    for target in targets:
        evidence, rounds, status = graph.initial(target), [], "completed"
        for number in range(1, ROUNDS + 1):
            try:
                response_format = constrained_schema(target, evidence, graph) if constrained else schema(fields)
                result = client.chat(prompt_for(target, evidence, number, paper_derivation=graph.paper_derivation),
                                     purpose=purpose, temperature=0, max_tokens=512, response_format=response_format, seed=4242)
            except LLMError:
                status = "incomplete"
                break
            try:
                answer = response_object(result, set(fields))
                validate_answer(answer, graph, target, evidence)
            except LLMError:
                # Kept for the error analysis of the report; verify() does not read it.
                rounds.append({"evidence_count": len(evidence), "status": "rejected", "text": result.text[:4000],
                               **provenance(result)})
                break
            rounds.append({"evidence_count": len(evidence), "status": "validated", "answer": answer, **provenance(result)})
            if answer["decision"] != "retrieve" or number == ROUNDS:
                break
            extra = graph.expand(answer["request_node"], answer["relation_contains"], set(evidence))
            if not extra:
                break
            evidence.extend(extra)
        records.append({"target": target, "status": status, "rounds": rounds, "evidence": evidence})
        if progress is not None:
            progress(len(records), len(targets), records[-1])
    incomplete = sum(item["status"] == "incomplete" for item in records)
    if incomplete == len(records) and client.requests == before and not any(row["rounds"] for row in records):
        return {**bundle, "status": "pending", "requests": 0, "records": []}
    return {**bundle, "status": "incomplete" if incomplete else "completed", "requests": client.requests - before,
            "records": records}


def verify(bundle, graph, truth):
    if (bundle["graph_sha256"] != graph.digest or bundle.get("dry_run")
            or bundle["provider"] not in {"openrouter", "qwen_local"} or not bundle["records"]):
        raise ValueError("Bản ghi tác nhân không khớp dữ liệu hoặc không phải lần chạy thật.")
    hits = answered = abstained = rejected = incomplete = 0
    seen = set()
    for item in bundle["records"]:
        target = item["target"]
        evidence = list(map(tuple, item["evidence"]))
        if (target in seen or target not in graph.subjects or len(evidence) != len(set(evidence))
                or not set(evidence) <= graph.fact_set or len(item["rounds"]) > ROUNDS
                or item["status"] not in {"completed", "incomplete"}
                or item["status"] == "completed" and not item["rounds"]):
            raise ValueError("Bản ghi tác nhân có mục tiêu hoặc bằng chứng không hợp lệ.")
        seen.add(target)
        expected = graph.initial(target)
        prediction, final_status = None, None
        for n, row in enumerate(item["rounds"], 1):
            if len(expected) != row["evidence_count"] or evidence[:len(expected)] != expected:
                raise ValueError("Các vòng truy xuất không khớp bằng chứng đã lưu.")
            if row["provider"] != bundle["provider"] or row["model"] != bundle["model"]:
                raise ValueError("Phản hồi không thuộc lần chạy đang xác minh.")
            if row["status"] == "rejected" and n == len(item["rounds"]):
                final_status = "rejected"
                break
            if row["status"] != "validated":
                raise ValueError("Trạng thái vòng đánh giá không hợp lệ.")
            answer = row["answer"]
            prediction = validate_answer(answer, graph, target, expected)
            final_status = answer["decision"]
            if n < len(item["rounds"]) and final_status != "retrieve":
                raise ValueError("Vòng cuối xuất hiện giữa bản ghi tác nhân.")
            if final_status == "retrieve" and n < ROUNDS and (n < len(item["rounds"]) or item["status"] == "incomplete"):
                expected += graph.expand(answer["request_node"], answer["relation_contains"], set(expected))
        if expected != evidence:
            raise ValueError("Bản ghi chứa bằng chứng ngoài quy trình truy xuất.")
        if item["status"] == "incomplete":
            incomplete += 1
        elif final_status == "rejected":
            rejected += 1
        elif prediction is None:
            abstained += 1
        else:
            answered += 1
            hits += int(prediction in truth.get(target, ()))
    total = len(seen)
    if total != bundle["subjects"]:
        raise ValueError("Bản ghi thiếu mục tiêu đã đăng ký.")
    report = {"subjects": total, "answered": answered, "hits": hits, "abstained": abstained,
              "rejected": rejected, "incomplete": incomplete, "rho": hits / total if total and not incomplete else None}
    if graph.paper_derivation:
        report["hits_passing_four_criteria"] = hits
    return report

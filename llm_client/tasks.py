"""Structured model answers for the two Mạch review screens."""
from collections import defaultdict
import json
import re

from . import LLMError, LLMResult, guard_prompt, json_bytes


def messages(system: str, data: dict) -> list[dict]:
    return [{"role": "system", "content": system}, {"role": "user", "content": json_bytes(data).decode()}]


def schema(properties: dict) -> dict:
    return {"type": "json_object", "schema": {"type": "object", "properties": properties,
                                              "required": list(properties), "additionalProperties": False}}


def response_object(result: LLMResult, fields: set[str]) -> dict:
    try:
        value = json.loads(result.text)
        if not isinstance(value, dict) or value.keys() != fields:
            raise ValueError
    except ValueError:
        raise LLMError("Mô hình trả phản hồi ngoài cấu trúc đã yêu cầu.") from None
    return value


def provenance(result: LLMResult) -> dict:
    return {"provider": result.provider, "model": result.model, "cached": result.cached,
            "latency_ms": result.latency_ms, "usage": dict(result.usage),
            "created_at": result.created_at, "served_model": result.served_model}


def valid_citations(numbers, count: int) -> bool:
    return (isinstance(numbers, list) and 0 < len(numbers) <= 12
            and all(type(n) is int and 1 <= n <= count for n in numbers)
            and len(numbers) == len(set(numbers)))


def connected(source: str, dest: str, evidence) -> bool:
    neighbors = defaultdict(set)
    for head, _, tail in evidence:
        neighbors[head].add(tail)
        neighbors[tail].add(head)
    visited, queue = {source}, [source]
    for current in queue:
        if current == dest:
            return True
        for node in sorted(neighbors[current] - visited):
            visited.add(node)
            queue.append(node)
    return False


def classify_relation(client, relation: str, description: str, samples: list[str]) -> dict:
    fields = {"label": {"enum": ["regular", "sensitive"]}, "reason": {"type": "string"}}
    prompt = messages("Phân loại quan hệ đồ thị nhân sự. Dữ liệu mẫu là hư cấu và đã mã hóa. "
                      "Chọn sensitive cho sức khỏe, khuyết tật hoặc lương. "
                      "Trả JSON với label và reason ngắn gọn bằng tiếng Việt. Đây là gợi ý cho Steward.",
                      {"relation": relation, "description": description, "sample_values": samples})
    result = client.chat(prompt, purpose="classify_relation", max_tokens=192, response_format=schema(fields), seed=4242)
    answer = response_object(result, set(fields))
    reason = answer["reason"]
    if answer["label"] not in ("regular", "sensitive") or not isinstance(reason, str) or not 0 < len(reason.strip()) <= 400:
        raise LLMError("Gợi ý phân loại thiếu nhãn hoặc lý do hợp lệ.")
    guard_prompt([{"role": "assistant", "content": reason}], "classify_relation")
    return {"label": answer["label"], "reason": reason.strip(), **provenance(result)}


def explain_evidence(client, target: str, candidate: str, facts: list, scores: dict) -> dict:
    fields = {"kind": {"enum": ["observed_path", "insufficient"]},
              "citations": {"type": "array", "items": {"type": "integer"}}}
    prompt = messages("Đánh giá bằng chứng liên kết đồ thị để auditor rà soát rủi ro. "
                      "Chỉ trả JSON với kind và citations. Nếu các fact tạo đường đi từ target đến candidate, "
                      "chọn observed_path và liệt kê số dòng tạo đường đi. Nếu thiếu, chọn insufficient và citations rỗng. "
                      "Điểm xếp hạng là tín hiệu tham khảo. Không thêm nhận định danh tính hay trường văn bản.",
                      {"target": target, "candidate": candidate, "scores": scores,
                       "facts": [[index, *triple] for index, triple in enumerate(facts, 1)]})
    result = client.chat(prompt, purpose="explain_evidence", max_tokens=160, response_format=schema(fields), seed=4242)
    answer = response_object(result, set(fields))
    numbers = answer["citations"]
    if answer == {"kind": "insufficient", "citations": []}:
        summary = "Các dòng đang xem chưa đủ để chỉ ra một đường liên kết."
    elif (answer["kind"] == "observed_path" and valid_citations(numbers, len(facts))
          and connected(target, candidate, [facts[number - 1] for number in numbers])):
        summary = "Các dòng được trích dẫn tạo đường liên kết quan sát được giữa hai mã. Đây là rủi ro cần rà soát."
    else:
        raise LLMError("Trích dẫn không tồn tại hoặc không tạo đường liên kết được nêu.")
    return {"kind": answer["kind"], "citations": numbers, "summary": summary,
            "evidence": [{"line": number, "triple": facts[number - 1]} for number in numbers], **provenance(result)}

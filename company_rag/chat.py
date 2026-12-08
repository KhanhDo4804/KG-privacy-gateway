"""Trusted CLI for Minh Hòa v3 RAG and scoped session aliases."""
from __future__ import annotations

import argparse
import json
from math import ceil
import re
import sys
from time import monotonic
from uuid import uuid4

import psycopg

from audit_storage.postgres import PostgresStorageError
from audit_storage.settings import Settings
from llm_client import LLM_NOT_CONFIGURED, LLMClient, LLMError, LLMNotConfigured, guard_prompt
from llm_client.tasks import messages, provenance, response_object, schema

from .chat_storage import KnowledgeStore, contact_id, prepare
from .knowledge import CHAT_DATASET, normalized, retrieve


CONTACT_REQUESTS = {
    "email cua toi": "email",
    "dia chi email cua toi": "email",
    "ten cua toi": "full_name",
    "ho ten cua toi": "full_name",
}
CONTACT_LABELS = {"email": "Email", "full_name": "Họ tên"}
ALIAS_PATTERN = re.compile(r"PII_[A-Za-z0-9_-]{24}")


def _source_rows(chunks: list[dict]) -> list[dict]:
    return [{key: row[key] for key in ("id", "title", "text")} for row in chunks]


def _estimate(prompt: list[dict], purpose: str) -> dict:
    return {"status": "pending", "dry_run": True, "planned_calls": 1, "requests": 0,
            "prompt_bytes": len(guard_prompt(prompt, purpose))}


def _contact_prompt(field: str, alias: str) -> list[dict]:
    return messages("Trả lại đúng mã tham chiếu của trường được yêu cầu. Chỉ trả JSON có trường reference.",
                    {"field_label": CONTACT_LABELS[field], "reference": alias})


def _citations(result, allowed: dict) -> list[str]:
    answer = response_object(result, {"status", "citations"})
    citations = answer["citations"]
    if not (isinstance(citations, list) and len(citations) <= len(allowed)
            and all(isinstance(code, str) and code in allowed for code in citations)
            and len(set(citations)) == len(citations)):
        raise LLMError("Mã trích dẫn nằm ngoài tài liệu đã truy xuất.")
    if answer["status"] != ("cited" if citations else "insufficient"):
        raise LLMError("Phản hồi thiếu trích dẫn hợp lệ.")
    return citations


class Gateway:
    def __init__(self, store: KnowledgeStore, seed: int, client: LLMClient | None, *,
                 employee: str | None = None, ttl_seconds: int = 300):
        if type(ttl_seconds) is not int or not 1 <= ttl_seconds <= 900:
            raise ValueError("Thời hạn phiên phải từ 1 đến 900 giây.")
        self.store = store
        self.client = client
        self.version, self.document = store.load(seed)
        self.source_id = None
        if employee is not None:
            if not re.fullmatch(r"SRC_[0-9]{5}", employee):
                raise ValueError("Mã hồ sơ mô phỏng không hợp lệ.")
            self.source_id = contact_id(self.version, employee)
            if not store.contains_contact(self.version, self.source_id):
                raise ValueError("Hồ sơ mô phỏng không có trong phiên bản đã chọn.")
        self.session_id = str(uuid4())
        self.deadline = monotonic() + ttl_seconds

    def ask(self, question: str, *, dry_run: bool = False) -> dict:
        if not question.strip() or len(question) > 1000:
            raise ValueError("Câu hỏi phải chứa từ 1 đến 1000 ký tự.")
        if monotonic() >= self.deadline:
            return {"status": "expired", "message": "Phiên đã hết hạn. Hãy mở phiên mới."}
        field = CONTACT_REQUESTS.get(normalized(question))
        if field:
            return self._contact(field, dry_run=dry_run)
        chunks = _source_rows(retrieve(self.document, question))
        if not chunks:
            return {"status": "insufficient", "message": "Kho tri thức chưa có tài liệu phù hợp."}
        prompt = messages(
            "Bạn chọn trích dẫn từ tài liệu Minh Hòa đã duyệt. Dựa vào thứ tự truy xuất để chọn mã tài liệu "
            "hữu ích. Chỉ trả JSON với status = cited hoặc insufficient, citations là danh sách mã.",
            {"retrieved_documents": chunks},
        )
        if dry_run:
            return _estimate(prompt, "company_rag")
        response_format = schema({
            "status": {"type": "string", "enum": ["cited", "insufficient"]},
            "citations": {"type": "array", "items": {"type": "string", "enum": [row["id"] for row in chunks]}},
        })
        allowed = {row["id"]: row for row in chunks}
        try:
            if self.client is None:
                raise LLMNotConfigured(LLM_NOT_CONFIGURED)
            result = self.client.chat(prompt, purpose="company_rag", max_tokens=160, response_format=response_format,
                                      validate=lambda response: _citations(response, allowed))
            citations = _citations(result, allowed)
            if not citations:
                return {"status": "insufficient", "message": "Tài liệu chưa đủ để trả lời.", "llm": provenance(result)}
        except LLMNotConfigured:
            return self._retrieval_only(chunks, LLM_NOT_CONFIGURED)
        except LLMError:
            return self._retrieval_only(chunks, "Chưa có phản hồi LLM được kiểm chứng.")
        return {"status": "cited", "knowledge_sha256": self.version, "llm": provenance(result),
                "citations": [allowed[code] for code in citations]}

    def _retrieval_only(self, chunks, message):
        return {"status": "pending", "message": message, "knowledge_sha256": self.version, "retrieved": chunks}

    def _contact(self, field: str, *, dry_run: bool) -> dict:
        if self.source_id is None:
            return {"status": "denied", "message": "Phiên này chưa được gán hồ sơ liên hệ mô phỏng."}
        if dry_run:
            return _estimate(_contact_prompt(field, "PII_" + "A" * 24), "gateway_contact")
        if self.client is None or (self.client.provider != "mock" and not self.client.can_call):
            return {"status": "pending", "message": LLM_NOT_CONFIGURED}
        ttl = ceil(self.deadline - monotonic())
        if ttl < 1:
            return {"status": "expired", "message": "Phiên đã hết hạn."}
        alias = self.store.session_alias(self.session_id, CHAT_DATASET, self.version, "employee",
                                         self.source_id, field, ttl_seconds=ttl)
        if not ALIAS_PATTERN.fullmatch(alias):
            raise PostgresStorageError("Alias phiên có định dạng không hợp lệ.")
        try:
            result = self.client.chat(_contact_prompt(field, alias), purpose="gateway_contact", max_tokens=128,
                                      response_format=schema({"reference": {"type": "string", "enum": [alias]}}))
            if response_object(result, {"reference"})["reference"] != alias:
                raise LLMError("Alias không khớp với yêu cầu.")
        except LLMError:
            return {"status": "pending", "message": "Chưa có phản hồi LLM hợp lệ cho yêu cầu liên hệ."}
        if monotonic() >= self.deadline:
            return {"status": "expired", "message": "Phiên đã hết hạn."}
        contact = self.store.resolve_session_alias(self.session_id, alias)
        if (contact is None or contact["source_id"] != self.source_id or contact["source_field"] != field
                or contact["entity_type"] != "employee" or monotonic() >= self.deadline):
            return {"status": "denied", "message": "Alias đã hết hạn hoặc nằm ngoài phạm vi của phiên."}
        return {"status": "resolved", "field": CONTACT_LABELS[field], "value": contact["value"],
                "llm": provenance(result)}


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Chatbot nội bộ và Gateway Minh Hòa v3")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("prepare", help="Nạp tri thức và danh bạ mô phỏng")
    ask = commands.add_parser("ask", help="Hỏi một câu")
    chat = commands.add_parser("chat", help="Mở phiên tương tác")
    for command in commands.choices.values():
        command.add_argument("--seed", type=int, default=4242)
    for command in (ask, chat):
        command.add_argument("--employee", help="Gán hồ sơ mô phỏng cho phiên nội bộ")
        command.add_argument("--ttl", type=int, default=300, help="Số giây hiệu lực của phiên")
    ask.add_argument("--dry-run", action="store_true", help="Đếm lời gọi dự kiến và số byte, không gọi LLM")
    ask.add_argument("question")
    args = parser.parse_args(argv)
    settings = Settings.from_env()
    try:
        if not settings.postgres_vault_dsn or not settings.vault_encryption_key:
            raise ValueError("Thiếu cấu hình vault.")
        if args.command == "prepare":
            if not settings.postgres_admin_dsn:
                raise ValueError("Thiếu cấu hình PostgreSQL quản trị.")
            print(json.dumps(prepare(args.seed, settings), ensure_ascii=False))
            return 0
        store = KnowledgeStore(settings.postgres_vault_dsn, settings.vault_encryption_key)
        client = None
        if args.command == "chat" or not args.dry_run:
            try:
                candidate = LLMClient()
                if candidate.provider == "openrouter":
                    client = candidate
            except (LLMNotConfigured, ValueError):
                pass
        gateway = Gateway(store, args.seed, client, employee=args.employee, ttl_seconds=args.ttl)
        if args.command == "ask":
            print(json.dumps(gateway.ask(args.question, dry_run=args.dry_run), ensure_ascii=False))
            return 0
        while True:
            question = input("Bạn> ").strip()
            if question.casefold() in {"/thoát", "/quit"}:
                return 0
            if not question:
                continue
            if len(question) > 1000:
                print("Câu hỏi vượt giới hạn 1000 ký tự.")
                continue
            result = gateway.ask(question)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            if result["status"] == "expired":
                return 0
    except EOFError:
        return 0
    except KeyboardInterrupt:
        return 130
    except (PostgresStorageError, psycopg.Error, OSError, KeyError, ValueError):
        print("Không thể xử lý phiên. Kiểm tra cấu hình, seed, quyền đọc vault và dữ liệu Minh Hòa v3.",
              file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

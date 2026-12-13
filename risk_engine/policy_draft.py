"""Draft and validate policy using aggregate schema statistics."""
from hashlib import sha256
from sqlite3 import Error as CacheError
from unicodedata import normalize

from llm_client import MAX_TOKENS, LLMClient, LLMError, json_bytes
from llm_client.tasks import provenance, response_object

from .export_gateway import CATALOG, ORDINARY, SENSITIVE
from .policy_draft_prompt import PROMPT_VERSION, SUPPLEMENT, SUPPLEMENT_VERSION, SYSTEM
from .policy_schema import DESCRIPTION_LIMIT, IDENTIFIER, PRIVATE_KEY

PURPOSE = "policy_draft"
DRAFTED = "Đã soạn nháp"
TIMEOUT_S = 300  # a table of 33 relations can take longer than the 60 s used for short answers
MAX_RERUNS = 2
LABELS = (ORDINARY, SENSITIVE, CATALOG)
CERTAINTY = ("cao", "trung_binh", "thap")
NAME_BASIS = "ten_quan_he"
NOT_MENTIONED = "khong_nhac"
MENTIONS = (SENSITIVE, ORDINARY, NOT_MENTIONED)
# Share of a relation's facts behind `ANO_` in the draft. A pipeline that works leaves it near 0 or near 1.
# Set on 13/12/2026 before any real draft was requested; the flags only guide the reviewer and change no score.
MASKED_SHARE_LOW = 0.05
MASKED_SHARE_HIGH = 0.90
PARTLY_MASKED = "Có thể che thừa hoặc che sót"
UNMASKED = "Có thể quên che"
OVERMASKED = "Có thể che thừa"
CONFLICT = "Mâu thuẫn"
NO_BASIS = "Không có căn cứ"
LOW_CERTAINTY = "Chắc chắn thấp"
LABEL_FLAGS = {PARTLY_MASKED, UNMASKED, OVERMASKED, CONFLICT}
FIELDS = {
    "quan_he": {"type": "string"},
    "loai": {"type": "string", "enum": list(LABELS)},
    "kieu_dau": {"type": "string"},
    "kieu_duoi": {"type": "string"},
    "nguoi_ngoai_biet": {"type": "string", "enum": ["co", "khong"]},
    "can_cu": {"type": "string"},
    "chac_chan": {"type": "string", "enum": list(CERTAINTY)},
    "mo_ta_noi": {"type": "string", "enum": list(MENTIONS)},
    "trich_mo_ta": {"type": "string"},
}
ROW_SCHEMA = {"type": "object", "properties": FIELDS, "required": list(FIELDS), "additionalProperties": False}
RESPONSE_FORMAT = {
    "type": "json_schema",
    "json_schema": {"name": "gateway_policy_draft", "strict": True, "schema": {
        "type": "object", "required": ["relations"], "additionalProperties": False,
        "properties": {"relations": {"type": "array", "items": ROW_SCHEMA}},
    }},
}


def original_only(stats: list[dict]) -> list[dict]:
    """Statistics without anything read from the draft (experiment condition c)."""
    return [{"quan_he": row["quan_he"], "kg_goc": row["kg_goc"], "chieu_xuoi": row["chieu_xuoi"],
             "person_tail": bool(row["kg_goc"]["person_tails"])} for row in stats]


def draft_messages(description: str, stats: list[dict], only: set[str] | None = None) -> list[dict]:
    """`only`: ask for these relations and send the rest of the statistics as context."""
    if len(description) > DESCRIPTION_LIMIT:
        raise ValueError("Mô tả tối đa 2.000 ký tự.")
    # JSON quoting keeps delimiters supplied by the employee inside the description string.
    quoted = json_bytes(description).decode().replace("<", "\\u003c").replace(">", "\\u003e")
    content = f"<mo_ta_tham_khao>\n{quoted}\n</mo_ta_tham_khao>\nThong ke schema:\n{json_bytes(stats).decode()}"
    if only is not None:
        content += f"\nQuan he can soan nhap:\n{json_bytes(sorted(only)).decode()}"
    return [{"role": "system", "content": SYSTEM if only is None else SYSTEM + SUPPLEMENT}, {"role": "user", "content": content}]


def _validated(result, expected: set[str]) -> list[dict]:
    rows = response_object(result, {"relations"})["relations"]
    if not isinstance(rows, list) or len(rows) != len(expected):
        raise LLMError("LLM chưa trả đúng tập quan hệ.")
    seen = set()
    for row in rows:
        if (not isinstance(row, dict) or row.keys() != FIELDS.keys()
                or not all(isinstance(value, str) for value in row.values())):
            raise LLMError("LLM trả hàng sai cấu trúc.")
        if row["quan_he"] not in expected or row["quan_he"] in seen:
            raise LLMError("LLM chưa trả đúng tập quan hệ.")
        if (row["loai"] not in LABELS or row["chac_chan"] not in CERTAINTY
                or row["nguoi_ngoai_biet"] not in ("co", "khong")
                or any(not IDENTIFIER.fullmatch(row[key]) or PRIVATE_KEY.search(row[key]) for key in ("kieu_dau", "kieu_duoi"))
                or row["mo_ta_noi"] not in MENTIONS or len(row["trich_mo_ta"]) > DESCRIPTION_LIMIT
                or not row["can_cu"].strip() or len(row["can_cu"]) > DESCRIPTION_LIMIT):
            raise LLMError("LLM trả giá trị ngoài tập hợp lệ.")
        seen.add(row["quan_he"])
    return rows


def _plain(text: str) -> str:
    """Ignore case and spacing when checking a quote; accents still count."""
    return " ".join(normalize("NFC", text).casefold().split())


def _quoted(quote: str, description: str) -> bool:
    return bool(_plain(quote)) and _plain(quote) in _plain(description)


def label_flags(row: dict, stat: dict, label: str | None) -> list[str]:
    """Flags computed by code for `label`; None (no proposal yet) leaves only the share of masked facts.

    A reverse relation keeps its people at the tail, so it is counted there."""
    draft = stat["ban_nhap"]
    masked = draft["ano_tails" if stat["chieu_xuoi"] else "ano_heads"]
    flags = []
    if draft["facts"] and MASKED_SHARE_LOW < masked / draft["facts"] < MASKED_SHARE_HIGH:
        flags.append(PARTLY_MASKED)
    if label == SENSITIVE and draft["facts"] and not masked:
        flags.append(UNMASKED)
    if label == ORDINARY and masked:
        flags.append(OVERMASKED)
    if label and row.get("mo_ta_noi") not in (None, NOT_MENTIONED, label):
        flags.append(CONFLICT)
    return flags


def draft_client(provider: str | None = None) -> LLMClient:
    return LLMClient(provider=provider, timeout=TIMEOUT_S)


def fallback_rows(stats: list[dict]) -> list[dict]:
    """The table before any LLM proposal: every relation sensitive, types left to the reviewer."""
    return [{"quan_he": stat["quan_he"], "loai": SENSITIVE, "kieu_dau": "", "kieu_duoi": "", "nguoi_ngoai_biet": "khong",
             "chieu_xuoi": stat["chieu_xuoi"], "can_cu": None, "chac_chan": None, "mo_ta_noi": None, "trich_mo_ta": None,
             "loai_de_xuat": None, "flags": label_flags({}, stat, None)} for stat in stats]


def draft_policy(description: str, stats: list[dict], *, client_factory=draft_client,
                 allow_mock: bool = False, safe_text=None, hide_draft: bool = False, only: set[str] | None = None) -> dict:
    messages = draft_messages(description, original_only(stats) if hide_draft else stats, only)
    stats = [row for row in stats if only is None or row["quan_he"] in only]
    by_name = {row["quan_he"]: row for row in stats}
    meta = {"status": "LLM chưa chạy", "provider": None, "model": None, "served_model": None, "ly_do": None,
            "usage": {}, "prompt_sha256": sha256(json_bytes(messages)).hexdigest(),
            "prompt_version": PROMPT_VERSION if only is None else SUPPLEMENT_VERSION}
    fallback = fallback_rows(stats)
    raw = None
    rows = []

    def validate(result):
        nonlocal raw, rows
        raw = result.text
        meta.update(provenance(result))
        rows = _validated(result, set(by_name))
        if safe_text:
            # A type that matches a node value is left for the reviewer instead of losing the whole draft.
            for row in rows:
                for key in ("kieu_dau", "kieu_duoi"):
                    try:
                        safe_text(row[key])
                    except ValueError:
                        row[key] = ""

    try:
        client = client_factory()
        meta.update(provider=client.provider, model=client.model)
        if client.provider == "mock" and not allow_mock:
            return {"rows": fallback, "meta": meta, "raw": raw}
        if client.provider != "mock" and not client.can_call:
            return {"rows": fallback, "meta": meta, "raw": raw}
        client.chat(messages, purpose=PURPOSE, max_tokens=MAX_TOKENS, response_format=RESPONSE_FORMAT, validate=validate)
        meta["status"] = DRAFTED
    except (LLMError, ValueError, OSError, CacheError) as error:
        meta["ly_do"] = str(error) if isinstance(error, LLMError) else "Lỗi cấu hình hoặc kết nối LLM."
        return {"rows": fallback, "meta": meta, "raw": raw}
    for row in rows:
        stat = by_name[row["quan_he"]]
        flags = []
        row["chieu_xuoi"] = stat["chieu_xuoi"]
        row["loai_de_xuat"] = row["loai"]
        if _plain(row["can_cu"]) == NAME_BASIS:
            row["can_cu"] = NAME_BASIS
        elif not _quoted(row["can_cu"], description):
            flags.append(NO_BASIS)
            row["can_cu"] = None
        if row["mo_ta_noi"] == NOT_MENTIONED:
            row["trich_mo_ta"] = ""
        elif not _quoted(row["trich_mo_ta"], description):
            row.update(mo_ta_noi=NOT_MENTIONED, trich_mo_ta="")
            if NO_BASIS not in flags:
                flags.append(NO_BASIS)
        if row["chac_chan"] == "thap":
            flags.append(LOW_CERTAINTY)
            row["loai"] = SENSITIVE
        row["flags"] = flags + label_flags(row, stat, row["loai_de_xuat"])
    return {"rows": sorted(rows, key=lambda row: row["quan_he"]), "meta": meta, "raw": raw}

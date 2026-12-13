"""Phase LP policy-request state and the review of a new relation table.

A request is `dang_soan_nhap` while a background thread waits for the LLM, then `cho_duyet`. `draft_job` holds the token
of the one draft allowed at a time; a result that comes back with another token is dropped. A draft cut off too often is
`loi_soan_nhap`: the reviewer reruns it or fills the fallback table by hand.
"""
from dataclasses import replace
from datetime import datetime, timezone
import secrets

from pydantic import BaseModel, ConfigDict, Field

from risk_engine.export_gateway import HEADER, ORDINARY, parse_relations
from risk_engine.gateway_audit import read_upload, two_key_case
from risk_engine.policy_draft import LABEL_FLAGS, LABELS, MAX_RERUNS, draft_policy, fallback_rows, label_flags
from risk_engine.policy_schema import EDITABLE_FIELDS, IDENTIFIER, inspect_schema

from .gateway_policy import HR_DOMAIN, DomainPolicy, PolicyError, csv_bytes

DRAFTING = "dang_soan_nhap"
PENDING = "cho_duyet"
FAILED = "loi_soan_nhap"
REJECTED = "bi_tu_choi"
AUDITED = "da_kiem_dinh"
MAX_RESUMES = 1  # automatic restarts over the life of a request, since the provider may charge for each call


class ReviewRows(BaseModel):
    model_config = ConfigDict(extra="forbid")
    relations: list[dict[str, str]]


class ApprovePolicy(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mien: str = Field(pattern=r"^[a-z][a-z0-9_]{0,79}$")


class RejectPolicy(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    reason: str = Field(min_length=1, max_length=1000)


def request_view(run, *, admin=False, running=False):
    """`running`: this server has a live draft thread for the request. Without one, a drafting request may be rerun."""
    request = run["policy_request"]
    view = {key: run[key] for key in ("run_id", "kind", "created_at")}
    view.update({key: request.get(key) for key in ("status", "reason", "decided_at")})
    view.update({"mien": run.get("mien"), "policy_version": run.get("policy_version")})
    if admin:
        view.update({key: request[key] for key in ("description", "stats", "choices", "rows", "flags", "attempts")})
        view["account"] = run["account"]
        view["decided_by"] = request.get("decided_by")
        view["draft"] = {key: request["draft"][key] for key in ("meta", "rows")} if request["draft"] else None
        waiting = request["status"] in (PENDING, FAILED) or request["status"] == DRAFTING and not running
        view["reruns_remaining"] = max(0, MAX_RERUNS + 1 - request["attempts"]) if waiting and not request["choices"] else 0
        view["draft_started_at"] = (request.get("draft_job") or {}).get("started_at")
    return view


def _check_flags(inspection, rows):
    required = ("kieu_dau", "kieu_duoi")
    by_name = {row["quan_he"]: row for row in rows}
    flags = [{"quan_he": stat["quan_he"], "message": "Có người ở đuôi"}
             for stat in inspection.stats if stat["person_tail"] and not stat["chieu_xuoi"]]
    tails = [flag["quan_he"] for flag in flags
             if by_name.get(flag["quan_he"], {}).get("loai") == ORDINARY
             and not by_name[flag["quan_he"]].get("chieu_xuoi")]
    if tails:
        flags.append({"message": f"Cần xuất lại với người ở đầu các quan hệ thường: {', '.join(tails)}.", "blocking": True})
    if any(not all(row.get(key) for key in required) for row in rows):
        flags.append({"message": "Cần điền kiểu đầu và kiểu đuôi.", "blocking": True})
    elif rows:
        try:
            inspection.check_rows(parse_relations(csv_bytes([{col: row[col] for col in HEADER} for row in rows])))
        except ValueError as error:
            flags.append({"message": str(error), "blocking": True})
    return flags


def new_request(description, inspection, choices):
    rows = [] if choices else fallback_rows(inspection.stats)
    return {"description": description, "stats": inspection.stats, "status": PENDING, "draft_job": None,
            "choices": [{"mien": policy.name, "policy_version": policy.version} for policy in choices],
            "attempts": 0, "draft": None, "previous_drafts": [], "rows": rows, "edited": False,
            "flags": _check_flags(inspection, rows)}


def begin_draft(request, actor) -> str:
    """Claim the request for one draft and return its token. The caller holds the review lock and checks for a live thread."""
    if request["choices"]:
        raise PolicyError("Yêu cầu này chỉ cần chọn miền đã duyệt.", 409)
    if request["attempts"] >= MAX_RERUNS + 1:
        raise PolicyError("Đã hết số lần chạy lại LLM cho yêu cầu này.", 409)
    token = secrets.token_hex(8)
    request.update(status=DRAFTING, draft_job={
        "token": token, "started_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "actor": {key: actor[key] for key in ("email", "role")}})
    return token


def resume_draft(request) -> str | None:
    """After a restart: a token for the one automatic retry, or None once it is used up and the request is marked failed."""
    if request.get("resumes", 0) >= MAX_RESUMES:
        request.update(status=FAILED, draft_job=None)
        return None
    token = begin_draft(request, request["draft_job"]["actor"])
    request["resumes"] = request.get("resumes", 0) + 1
    return token


def holds_draft(request, token) -> bool:
    return request["status"] == DRAFTING and (request.get("draft_job") or {}).get("token") == token


def propose(request, inspection):
    return draft_policy(request["description"], inspection.stats, safe_text=inspection.description)


def finish_draft(request, inspection, draft):
    """Store the proposal and hand the request to the reviewer; returns the log detail."""
    if request["draft"] is not None:
        request["previous_drafts"].append(request["draft"])
    request.update(status=PENDING, draft_job=None, stats=inspection.stats, draft=draft)
    request["attempts"] += 1
    if not request["edited"]:
        request["rows"] = draft["rows"]
    request["flags"] = _check_flags(inspection, request["rows"])
    return {key: draft["meta"][key] for key in ("status", "provider", "model", "served_model", "prompt_sha256", "prompt_version")}


def edit_request(request, inspection, edits):
    if request["choices"]:
        raise PolicyError("Yêu cầu này chỉ cần chọn miền đã duyệt.", 409)
    table = {row["quan_he"]: dict(row) for row in request["rows"]}
    stats = {stat["quan_he"]: stat for stat in inspection.stats}
    changes = []
    for edit in edits:
        name = edit.get("quan_he")
        if name not in table or edit.keys() - {"quan_he", *EDITABLE_FIELDS}:
            raise PolicyError("Quan hệ hoặc cột sửa không hợp lệ.")
        row = table[name]
        for key in EDITABLE_FIELDS:
            if key not in edit:
                continue
            value = edit[key]
            if (key == "loai" and value not in LABELS or key == "chieu_xuoi" and value not in inspection.names | {""}
                    or key in {"kieu_dau", "kieu_duoi"} and value and not IDENTIFIER.fullmatch(value)):
                raise PolicyError("Giá trị sửa trong bảng chính sách không hợp lệ.")
            if key in {"kieu_dau", "kieu_duoi"} and value:
                inspection.description(value)
            if row[key] != value:
                changes.append({"quan_he": name, "cot": key, "old": row[key], "new": value})
                row[key] = value
                if key == "loai":
                    row["flags"] = ([flag for flag in row["flags"] if flag not in LABEL_FLAGS]
                                    + label_flags(row, stats[name], value))
    rows = list(table.values())
    request.update(rows=rows, edited=True, flags=_check_flags(inspection, rows))
    return changes


def approve_request(policy_store, request, inspection, name, files, settings):
    if request["choices"]:
        choice = next((choice for choice in request["choices"] if choice["mien"] == name), None)
        policy = policy_store.domain(name, "nhay_cam")
        if choice is None or policy is None or policy.version != choice["policy_version"]:
            raise PolicyError("Miền không nằm trong lựa chọn hoặc chính sách miền vừa thay đổi.", 409)
        if not inspection.names <= policy.rows.keys():
            raise PolicyError("Chính sách miền không còn đủ quan hệ.", 409)
    else:
        if name == HR_DOMAIN:
            raise PolicyError("Chọn tên miền mới hoặc một miền đã tạo từ yêu cầu kiểm định.")
        if not request["rows"]:
            raise PolicyError("Cần hoàn thành bảng chính sách trước khi duyệt.")
        rows = [{col: row[col] for col in HEADER} for row in request["rows"]]
        content = csv_bytes(rows)
        person_type = inspection.check_rows(parse_relations(content))
        current = policy_store.domain(name, "nhay_cam")
        if current:
            if person_type != current.person_type:
                raise PolicyError("Kiểu node người phải khớp chính sách hiện hành của miền.")
            combined = {**current.rows, **parse_relations(content)}
            content = csv_bytes([combined[key] for key in sorted(combined)])
            parse_relations(content)
        version = current.version + 1 if current else 1
        if current and current.content == content:
            version = current.version
        policy = DomainPolicy(name, version, None, content, person_type)
    settings = replace(settings, mien=policy.name, person_type=policy.person_type)
    if policy.name != HR_DOMAIN:
        inspection.check_rows({key: row for key, row in policy.rows.items() if key in inspection.names}, check_inverses=False)
    inputs = read_upload({**files, "quan_he.csv": policy.content}, "nhay_cam", policy.content, settings)
    two_key_case(inputs, settings)
    return policy, settings, inputs

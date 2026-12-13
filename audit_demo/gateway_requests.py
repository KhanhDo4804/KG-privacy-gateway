"""Phase LP policy-request state and the review of a new relation table.

A request is `dang_soan_nhap` while a background thread waits for the LLM, then `cho_duyet`. `draft_job` holds the token
of the one draft allowed at a time; a result that comes back with another token is dropped. A draft cut off too often is
`loi_soan_nhap`: the reviewer reruns it or fills the fallback table by hand.

When approved domains share relation names with the upload, the reviewer picks a `choice`: add the missing relations to one
of them (`bo_sung`; its approved rows are locked) or start a new domain (`mien_moi`; their labels are shown for reference).
With several such domains the request is `cho_chon_mien` and no draft runs until the choice. With one, drafting starts as
`bo_sung` and the reviewer may still switch.
"""
from dataclasses import replace
from datetime import datetime, timezone
import secrets
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from risk_engine.export_gateway import HEADER, ORDINARY, parse_relations
from risk_engine.gateway_audit import read_upload, two_key_case
from risk_engine.policy_draft import LABEL_FLAGS, LABELS, MAX_RERUNS, draft_policy, fallback_rows, label_flags
from risk_engine.policy_schema import EDITABLE_FIELDS, IDENTIFIER, inspect_schema

from .gateway_policy import HR_DOMAIN, DomainPolicy, PolicyError, csv_bytes

DRAFTING = "dang_soan_nhap"
PENDING = "cho_duyet"
FAILED = "loi_soan_nhap"
CHOOSING = "cho_chon_mien"
REJECTED = "bi_tu_choi"
AUDITED = "da_kiem_dinh"
OPEN = (PENDING, FAILED, CHOOSING)
SUPPLEMENT, NEW_DOMAIN = "bo_sung", "mien_moi"
OTHER_LABEL = "Khác miền "
MAX_RESUMES = 1  # automatic restarts over the life of a request, since the provider may charge for each call


CHOOSE_FIRST = "Cần chọn bổ sung vào miền đã có hay tạo miền mới trước."


class ReviewRows(BaseModel):
    model_config = ConfigDict(extra="forbid")
    relations: list[dict[str, str]]


class ApprovePolicy(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mien: str = Field(pattern=r"^[a-z][a-z0-9_]{0,79}$")
    policy_version: int | None = None  # for `bo_sung`: the version of the locked rows the reviewer saw


class ChooseDomain(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kieu: Literal["bo_sung", "mien_moi"]
    mien: str | None = Field(default=None, pattern=r"^[a-z][a-z0-9_]{0,79}$")


class RejectPolicy(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    reason: str = Field(min_length=1, max_length=1000)


def domain_title(name: str) -> str:
    return "Nhân sự" if name == HR_DOMAIN else name


def request_view(run, *, admin=False, running=False):
    """`running`: this server has a live draft thread for the request. Without one, a drafting request may be rerun."""
    request = run["policy_request"]
    view = {key: run[key] for key in ("run_id", "kind", "created_at")}
    view.update({key: request.get(key) for key in ("status", "reason", "decided_at")})
    view.update({"mien": run.get("mien"), "policy_version": run.get("policy_version")})
    if admin:
        view.update({key: request[key] for key in ("description", "stats", "choices", "rows", "flags", "attempts")})
        view.update({key: request.get(key) for key in ("choice", "overlaps", "added")})
        view["account"] = run["account"]
        view["decided_by"] = request.get("decided_by")
        view["draft"] = {key: request["draft"][key] for key in ("meta", "rows")} if request["draft"] else None
        waiting = request["status"] in OPEN or request["status"] == DRAFTING and not running
        view["reruns_remaining"] = max(0, MAX_RERUNS + 1 - request["attempts"]) if waiting and not request["choices"] else 0
        view["draft_started_at"] = (request.get("draft_job") or {}).get("started_at")
    return view


def _checked(inspection, rows, policy=None):
    """Check the whole table against both files; returns the table to approve and its person type.

    With `policy`, the table is that domain's policy plus the rows it does not have yet."""
    approved = policy.rows if policy else {}
    fresh = [{col: row[col] for col in HEADER} for row in rows if row["quan_he"] not in approved]
    table = {**approved, **{row["quan_he"]: row for row in fresh}}
    table = parse_relations(csv_bytes([table[name] for name in sorted(table)]))
    person_type = inspection.check_rows({name: row for name, row in table.items() if name in inspection.names}, approved=approved)
    if policy and person_type != policy.person_type:
        raise ValueError(f"Kiểu node người phải là {policy.person_type} như chính sách của miền {domain_title(policy.name)}.")
    return table, person_type


def _check_flags(inspection, rows, policy=None):
    required = ("kieu_dau", "kieu_duoi")
    by_name = {row["quan_he"]: row for row in rows}
    approved = policy.rows if policy else {}
    flags = [{"quan_he": stat["quan_he"], "message": "Có người ở đuôi"} for stat in inspection.stats
             if stat["person_tail"] and not stat["chieu_xuoi"] and stat["quan_he"] not in approved]
    tails = [flag["quan_he"] for flag in flags
             if by_name.get(flag["quan_he"], {}).get("loai") == ORDINARY
             and not by_name[flag["quan_he"]].get("chieu_xuoi")]
    if tails:
        flags.append({"message": f"Cần xuất lại với người ở đầu các quan hệ thường: {', '.join(tails)}.", "blocking": True})
    if any(not all(row.get(key) for key in required) for row in rows):
        flags.append({"message": "Cần điền kiểu đầu và kiểu đuôi.", "blocking": True})
    elif rows:
        try:
            _checked(inspection, rows, policy)
        except ValueError as error:
            flags.append({"message": str(error), "blocking": True})
    return flags


def target_policy(request, policy_store):
    """The domain this request adds relations to, as approved now; None for a new domain."""
    choice = request.get("choice")
    return policy_store.domain(choice["mien"], "nhay_cam") if choice and choice["kieu"] == SUPPLEMENT else None


def _other_label_flags(row, label):
    return [OTHER_LABEL + domain_title(other["mien"]) for other in row.get("nhan_tham_khao", ())
            if label and other["loai"] != label]


def _fill(request, inspection, policy_store, rows):
    """Set the table from `rows` (a proposal, the fallback or the current edits) and the choice."""
    policy = target_policy(request, policy_store)
    others = [] if policy else [found for found in (policy_store.domain(name, "nhay_cam") for name in policy_store.domain_names()) if found]
    others = [(other.name, other.rows) for other in others]
    by_name = {row["quan_he"]: row for row in rows}
    blank = {row["quan_he"]: row for row in fallback_rows(inspection.stats)}
    approved = policy.rows if policy else {}
    table = []
    for stat in inspection.stats:
        name = stat["quan_he"]
        if name in approved:
            row = {**blank[name], **approved[name], "flags": [], "khoa": True}
        else:
            row = dict(by_name.get(name, blank[name]))
            if policy:  # every person of the upload has this type in the locked rows, so no other value can be approved
                for column, end in (("kieu_dau", "person_heads"), ("kieu_duoi", "person_tails")):
                    if stat["kg_goc"][end] or stat["ban_nhap"][end]:
                        row[column] = policy.person_type
            else:
                row["nhan_tham_khao"] = [{"mien": other, "loai": table_[name]["loai"]} for other, table_ in others if name in table_]
                row["flags"] = row["flags"] + _other_label_flags(row, row["loai_de_xuat"])
        table.append(row)
    if policy:
        request["choice"]["policy_version"] = policy.version
    request.update(rows=table, flags=_check_flags(inspection, table, policy))


def outdated(request, policy_store) -> bool:
    policy = target_policy(request, policy_store) if request["status"] in (*OPEN, DRAFTING) else None
    return policy is not None and policy.version != request["choice"]["policy_version"]


def refresh(request, inspection, policy_store):
    """The domain got a new version while the request was open: show its current rows and lock what it has gained."""
    if outdated(request, policy_store):
        request["overlaps"] = policy_store.overlaps("nhay_cam", inspection.names)
        _fill(request, inspection, policy_store, request["rows"])


def new_request(description, inspection, choices, policy_store):
    overlaps = [] if choices else policy_store.overlaps("nhay_cam", inspection.names)
    choice = None
    if not choices and len(overlaps) < 2:
        choice = {"kieu": SUPPLEMENT if overlaps else NEW_DOMAIN, "mien": overlaps[0]["mien"] if overlaps else None,
                  "policy_version": None, "tu_dong": True}
    request = {"description": description, "stats": inspection.stats, "draft_job": None,
               "status": PENDING if choices or choice else CHOOSING,
               "choices": [{"mien": policy.name, "policy_version": policy.version} for policy in choices],
               "overlaps": overlaps, "choice": choice,
               "attempts": 0, "draft": None, "previous_drafts": [], "rows": [], "edited": False, "flags": []}
    if choice:
        _fill(request, inspection, policy_store, [])
    return request


def choose(request, inspection, policy_store, kind, name) -> bool:
    """Apply the reviewer's choice and drop the earlier table. Returns whether the LLM may still run; if not, the
    reviewer fills the fallback table by hand."""
    if request["choices"]:
        raise PolicyError("Yêu cầu này chỉ cần chọn miền đã duyệt.", 409)
    overlaps = policy_store.overlaps("nhay_cam", inspection.names)
    if kind == SUPPLEMENT and name not in {row["mien"] for row in overlaps} or kind == NEW_DOMAIN and name is not None:
        raise PolicyError("Chỉ bổ sung được vào miền có quan hệ trùng tên với bộ file.")
    current = request.get("choice")
    if current and (current["kieu"], current["mien"]) == (kind, name):
        raise PolicyError("Yêu cầu đang theo lựa chọn này. Muốn soạn lại thì chạy lại LLM.", 409)
    if request["draft"] is not None:
        request["previous_drafts"].append(request["draft"])
    request.update(choice={"kieu": kind, "mien": name, "policy_version": None, "tu_dong": False}, overlaps=overlaps,
                   status=PENDING, draft=None, draft_job=None, edited=False)
    _fill(request, inspection, policy_store, [])
    return request["attempts"] < MAX_RERUNS + 1


def begin_draft(request, actor) -> str:
    """Claim the request for one draft and return its token. The caller holds the review lock and checks for a live thread."""
    if request["choices"]:
        raise PolicyError("Yêu cầu này chỉ cần chọn miền đã duyệt.", 409)
    if request["status"] == CHOOSING:
        raise PolicyError(CHOOSE_FIRST, 409)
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


def propose(request, inspection, policy_store):
    policy = target_policy(request, policy_store)
    only = {"only": inspection.names - policy.rows.keys()} if policy else {}
    return draft_policy(request["description"], inspection.stats, safe_text=inspection.description, **only)


def finish_draft(request, inspection, draft, policy_store):
    """Store the proposal and hand the request to the reviewer; returns the log detail."""
    if request["draft"] is not None:
        request["previous_drafts"].append(request["draft"])
    request.update(status=PENDING, draft_job=None, stats=inspection.stats, draft=draft)
    request["attempts"] += 1
    if request["edited"]:
        refresh(request, inspection, policy_store)
    else:
        _fill(request, inspection, policy_store, draft["rows"])
    return {key: draft["meta"][key] for key in ("status", "provider", "model", "served_model", "prompt_sha256", "prompt_version")}


def edit_request(request, inspection, edits, policy_store):
    if request["choices"]:
        raise PolicyError("Yêu cầu này chỉ cần chọn miền đã duyệt.", 409)
    if request["status"] == CHOOSING:
        raise PolicyError(CHOOSE_FIRST, 409)
    table = {row["quan_he"]: dict(row) for row in request["rows"]}
    stats = {stat["quan_he"]: stat for stat in inspection.stats}
    changes = []
    for edit in edits:
        name = edit.get("quan_he")
        if name not in table or edit.keys() - {"quan_he", *EDITABLE_FIELDS}:
            raise PolicyError("Quan hệ hoặc cột sửa không hợp lệ.")
        row = table[name]
        if row.get("khoa"):
            raise PolicyError(f"Quan hệ {name} đã được duyệt ở miền {domain_title(request['choice']['mien'])} nên bị khóa. "
                              "Muốn đổi nhãn thì sửa ở trang Chính sách.")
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
                    row["flags"] = ([flag for flag in row["flags"] if flag not in LABEL_FLAGS and not flag.startswith(OTHER_LABEL)]
                                    + label_flags(row, stats[name], value) + _other_label_flags(row, value))
    rows = list(table.values())
    request.update(rows=rows, edited=True, flags=_check_flags(inspection, rows, target_policy(request, policy_store)))
    return changes


def approve_request(policy_store, request, inspection, name, files, settings, policy_version=None):
    """Build the policy to publish and the inputs to audit. `request["added"]` lists the relations the policy gains."""
    if request["status"] == CHOOSING:
        raise PolicyError(CHOOSE_FIRST, 409)
    if request["choices"]:
        choice = next((choice for choice in request["choices"] if choice["mien"] == name), None)
        policy = policy_store.domain(name, "nhay_cam")
        if choice is None or policy is None or policy.version != choice["policy_version"]:
            raise PolicyError("Miền không nằm trong lựa chọn hoặc chính sách miền vừa thay đổi.", 409)
        if not inspection.names <= policy.rows.keys():
            raise PolicyError("Chính sách miền không còn đủ quan hệ.", 409)
    else:
        if not request["rows"]:
            raise PolicyError("Cần hoàn thành bảng chính sách trước khi duyệt.")
        current = policy_store.domain(name, "nhay_cam")
        if target_policy(request, policy_store):
            if name != request["choice"]["mien"]:
                raise PolicyError(f"Yêu cầu đang bổ sung vào miền {domain_title(request['choice']['mien'])}. "
                                  "Muốn dùng miền khác thì đổi lựa chọn.")
            if policy_version != current.version:
                raise PolicyError(f"Chính sách miền {domain_title(name)} đang ở phiên bản {current.version}. Tải lại yêu cầu rồi duyệt.", 409)
        elif name == HR_DOMAIN or current and current.rows.keys() & inspection.names:
            raise PolicyError(f"Miền {domain_title(name)} đã có. Đặt tên khác, hoặc chọn bổ sung nếu bộ file trùng quan hệ với miền này.")
        table, person_type = _checked(inspection, request["rows"], current)
        request["added"] = sorted(table.keys() - (current.rows.keys() if current else set()))
        version = (current.version + 1 if request["added"] else current.version) if current else 1
        policy = DomainPolicy(name, version, None, csv_bytes([table[key] for key in sorted(table)]), person_type)
    settings = replace(settings, mien=policy.name, person_type=policy.person_type)
    if policy.name != HR_DOMAIN:
        inspection.check_rows({key: row for key, row in policy.rows.items() if key in inspection.names}, check_inverses=False)
    inputs = read_upload({**files, "quan_he.csv": policy.content}, "nhay_cam", policy.content, settings)
    two_key_case(inputs, settings)
    return policy, settings, inputs

"""Gateway audit of uploaded files: policy check, audit, Fix and the fixed draft (trusted zone).

The employee portal sends three files. The server adds the approved relation policy (docs/GATEWAY_APP.md, mục 4). This module reuses the
same reader, scorers, gates and Fix as the research code; it changes no scoring, threshold or ladder.

- `nhay_cam`: release-only audit of the two-key draft (`Case.evaluate`, gate `release_gate` of the plan; the
  steward's approval is outside the gate, docs mục 6), plus `exposed_sensitive_facts` = 0 (added 2026-12-13, AGENTS.md). Fix: ordinary facts on `ANO_` keys go back to the named key
  (`export_gateway.relabel`).
- `che_het`: generalize the draft directly with its own catalogue.

What a result holds is limited to aggregates and the `ANO_` keys the strongest structural method links correctly.
It never holds employee codes, public profiles, mapping rows, original facts or violation paths.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
import time
from unicodedata import combining, normalize

from company_rag.two_key_dataset import BaseRelease, plan_path
from company_rag.v3_dataset import ROOT, json_bytes
from fb15k_demo.baselines import METHODS, STRUCTURAL

from .export_gateway import (
    ORDINARY, PERSON, SENSITIVE, TWO_KEY, GatewayInputs, V3_1_OUTPUT, _check_release_keys, _employee_directory, _triples, bundle, parse_inputs,
    merge_relations, parse_mapping, parse_relations, parse_release,
    relabel, tsv_bytes,
)
from .full_mask_auditoring import PARENT_EDGES, generalize
from .full_mask_ladder import drop_rare_values
from .two_key_mitigation import Case

POLICY_COLUMNS = ("loai", "nguoi_ngoai_biet", "kieu_dau", "kieu_duoi", "chieu_xuoi")
@dataclass(frozen=True)
class Settings:
    """Server-side choices the client cannot send: public KG, two-key plan and the random-control labels."""
    seed: int = 4242
    two_key: str = "v3_3"
    corpus_label: str = "15"
    mien: str = "nhan_su"
    person_type: str = PERSON

    def __post_init__(self):
        if self.two_key not in TWO_KEY:
            raise ValueError("Phiên bản hai khóa không hợp lệ.")

    @classmethod
    def from_record(cls, saved: dict):
        return cls(**{key: value for key, value in saved.items() if key in cls.__dataclass_fields__})


class PolicyMismatch(ValueError):
    """The uploaded `quan_he.csv` differs from the approved policy; `differences` names each relation and column."""

    def __init__(self, differences: list[dict]):
        names = sorted({row["quan_he"] for row in differences})
        shown = ", ".join(names[:8]) + (f" và {len(names) - 8} quan hệ khác" if len(names) > 8 else "")
        super().__init__(f"quan_he.csv khác chính sách đã duyệt ở {len(names)} quan hệ: {shown}.")
        self.differences = differences


def policy_differences(uploaded: dict[str, dict], approved: dict[str, dict]) -> list[dict]:
    rows = []
    for name in sorted(uploaded.keys() | approved.keys()):
        if name not in approved:
            rows.append({"quan_he": name, "cot": "quan_he", "da_duyet": "(không có)", "tai_len": "có"})
        elif name not in uploaded:
            rows.append({"quan_he": name, "cot": "quan_he", "da_duyet": "có", "tai_len": "(không có)"})
        else:
            rows.extend({"quan_he": name, "cot": column, "da_duyet": approved[name][column], "tai_len": uploaded[name][column]}
                        for column in POLICY_COLUMNS if approved[name][column] != uploaded[name][column])
    return rows


class NameInValue(ValueError):
    """The draft carries a full name from `anh_xa.tsv` inside a value. The message never repeats the name."""


_DUPLICATE_SUFFIX = re.compile(r"[\s_]*[(\[#]?\s*\d+\s*[)\]]?\s*$")


def _words(text: str) -> tuple[str, ...]:
    """Words without case, accents, punctuation or extra spaces."""
    plain = "".join(char for char in normalize("NFD", text) if not combining(char)).casefold().replace("đ", "d")
    return tuple(re.findall(r"[^\W_]+", plain))


def name_lines(draft: bytes, inputs: GatewayInputs) -> list[tuple[int, str]]:
    """(line, relation) of draft rows whose value holds the full name of someone in `anh_xa.tsv`.

    `che_het`: every value. `nhay_cam`: values of sensitive facts; names in person positions are its named keys and
    are counted by `exposed_sensitive_facts`. A name is matched without its duplicate suffix, which also finds the
    suffixed form, and only when it has two words or more. Abbreviated names are not found."""
    return value_name_lines(draft, inputs.kind, inputs.release, inputs.mapping.values(), _labels(inputs, SENSITIVE))


def value_name_lines(draft: bytes, kind: str, release: dict, names, sensitive) -> list[tuple[int, str]]:
    exact = None
    if kind == "che_het":
        whole_names = sorted((name for name in names if len(_words(name)) >= 2), key=len, reverse=True)
        if whole_names:
            exact = re.compile("|".join(re.escape(normalize("NFC", name)) for name in whole_names), re.IGNORECASE)
    names = {_words(_DUPLICATE_SUFFIX.sub("", name)) for name in names}
    names = {name for name in names if len(name) >= 2}
    lengths = sorted({len(name) for name in names})
    types = {node["id"]: node["type"] for node in release["nodes"]}

    @lru_cache(maxsize=None)
    def holds_name(value: str) -> bool:
        if exact and exact.search(normalize("NFC", value)):
            return True
        words = _words(value)
        return any(words[start:start + size] in names for size in lengths for start in range(len(words) - size + 1))

    return [(number, relation) for number, (head, relation, tail) in enumerate(_triples(draft, "ban_nhap.tsv"), 1)
            if (kind == "che_het" or relation in sensitive)
            and any(types.get(value) != PERSON and holds_name(value) for value in (head, tail))]


def check_names(files: dict[str, bytes], inputs: GatewayInputs) -> None:
    found = name_lines(files["ban_nhap.tsv"], inputs)
    reject_names(found)


def reject_names(found: list[tuple[int, str]]) -> None:
    if found:
        shown = ", ".join(f"dòng {number} ({relation})" for number, relation in found[:5])
        more = f" và {len(found) - 5} dòng khác" if len(found) > 5 else ""
        raise NameInValue(f"ban_nhap.tsv còn họ tên trong giá trị ở {shown}{more}. "
                          "Cần xuất lại bản nháp từ pipeline che dữ liệu.")


def exception_block(files: dict[str, bytes], kind: str, settings: Settings, *, output: bytes | None = None) -> str | None:
    """Recheck original and, for exports, the actual fixed draft using the saved policy."""
    drafts = [files["ban_nhap.tsv"]]
    if output is not None:
        drafts.append(output)
    inputs = parse_upload(files, kind, settings)
    for index, draft in enumerate(drafts):
        # Fully masked Fix may introduce generalized relations absent from the input policy.
        # Those values still receive the same name check.
        if index and kind == "nhay_cam":
            inputs = parse_upload({**files, "ban_nhap.tsv": draft}, kind, settings)
        if name_lines(draft, inputs):
            return "Bản dữ liệu còn họ tên trong giá trị. Cần xuất lại bản nháp từ pipeline che dữ liệu."
        if kind == "nhay_cam" and exposed_sensitive_facts(inputs.release, _labels(inputs, SENSITIVE)):
            return "Bản dữ liệu còn fact nhạy cảm trên tên thật. Cần xuất lại bản nháp từ pipeline che dữ liệu."
    return None


def needs_new_draft(files: dict[str, bytes], kind: str, settings: Settings) -> bool:
    return exception_block(files, kind, settings) is not None


def parse_upload(files: dict[str, bytes], kind: str, settings: Settings) -> GatewayInputs:
    return parse_inputs(files, kind, seed=settings.seed, corpus=settings.corpus_label,
                        two_key=settings.two_key, person_type=settings.person_type, redact_private=True)


def read_upload(files: dict[str, bytes], kind: str, approved: bytes, settings: Settings) -> GatewayInputs:
    """Check the upload against the approved relation policy, then parse it.

    Raises ValueError, PolicyMismatch or NameInValue."""
    differences = policy_differences(parse_relations(files["quan_he.csv"]), parse_relations(approved))
    if differences:
        raise PolicyMismatch(differences)
    inputs = parse_upload(files, kind, settings)
    check_names(files, inputs)
    return inputs


def _labels(inputs: GatewayInputs, label: str) -> set[str]:
    return {name for name, row in inputs.relations.items() if row["loai"] == label}


def _pct(value: float) -> str:
    return f"{value * 100:.1f}".replace(".", ",") + "%"


def _methods(rows: dict) -> dict:
    """Aggregates of the nine methods, kept for the admin portal (the employee response leaves them out)."""
    return {name: {key: rows[name].get(key) for key in ("hits", "answered", "rho", "wilson_95", "mrr")}
            for name in METHODS}


# Two-key draft --------------------------------------------------------------------------------------------------

def two_key_case(inputs: GatewayInputs, settings: Settings | None = None) -> Case:
    plan = json.loads(plan_path(TWO_KEY[inputs.two_key][0]).read_bytes())
    sensitive = _labels(inputs, SENSITIVE)
    masked_of = {code: key for key, code in inputs.mapping.items()}
    identities = [{"employee_id": code, "identified_key": code, "masked_key": key}
                  for key, code in sorted(inputs.mapping.items())]
    if settings is not None and settings.mien != "nhan_su":
        plan["utility"] = {"unanswerable_cross_key_queries": [], "queries": []}
        plan["release"]["sensitive_relations"] = sorted(sensitive)
        triples = set()
        for head, relation, tail in inputs.original:
            row = inputs.relations[relation]
            if relation in sensitive:
                head, tail = (masked_of.get(key) if row[column] == settings.person_type else key
                              for key, column in ((head, "kieu_dau"), (tail, "kieu_duoi")))
                if head is None or tail is None:
                    raise ValueError("kg_goc.tsv có fact nhạy cảm của người không có trong anh_xa.tsv.")
            triples.add((head, relation, tail))
        triples = sorted(triples)
    else:
        if any(relation in sensitive and head not in masked_of for head, relation, _ in inputs.original):
            raise ValueError("kg_goc.tsv có fact nhạy cảm của người không có trong anh_xa.tsv.")
        triples = sorted({(masked_of[head] if relation in sensitive else head, relation, tail)
                          for head, relation, tail in inputs.original})
    base = BaseRelease([], triples, identities, {}, _labels(inputs, ORDINARY), inputs.inverses)
    return Case({"seed": inputs.seed}, {}, plan, base, inputs.corpus, inputs.release, [])


def exposed_sensitive_facts(graph: dict, sensitive: set[str]) -> int:
    """Sensitive facts with a person who is not behind an `ANO_` key, whether or not `anh_xa.tsv` lists the name."""
    open_people = {node["id"] for node in graph["nodes"] if node["type"] == PERSON and node["key_role"] != "masked"}
    return len({(head, relation, tail) for head, relation, tail in graph["triples"]
                if relation in sensitive and (head in open_people or tail in open_people)})


def two_key_result(case: Case, graph: dict, sensitive: set[str], *, check_queries: bool = True) -> dict:
    scored, rows = case.evaluate(graph, "none", with_rows=True)
    methods = scored["methods"]
    strongest = max(STRUCTURAL, key=lambda name: (methods[name]["hits"], -STRUCTURAL.index(name)))
    gate = scored["gate"]
    limits = case.plan["policy"]["release_gate"]
    checks = {key: value for key, value in gate["checks"].items() if key != "approval"}
    named_sensitive = exposed_sensitive_facts(graph, sensitive)
    checks["named_sensitive"] = named_sensitive == 0
    utility = scored["utility"]
    error = utility["median_relative_error"]
    reasons = []
    if not checks["named_sensitive"]:
        reasons.append(f"Còn {named_sensitive} fact nhạy cảm nằm trên tên thật (phải là 0). Fix không che thay được, "
                       "cần xuất lại bản nháp từ pipeline che dữ liệu.")
    if not checks["strict"]:
        reasons.append(f"Còn {scored['violations']} vi phạm luật một node trung gian (phải là {limits['max_strict_violations']}).")
    if not checks["schema"]:
        reasons.append(f"Còn {gate['schema_flags']} cờ kiểm tra schema G: quan hệ thường nằm trên mã ANO_ "
                       f"(phải là {limits['max_schema_flags']}).")
    if not checks["retained"]:
        reasons.append(f"Chỉ giữ {_pct(utility['retained_ordinary_fraction'])} fact thường "
                       f"(cần ít nhất {_pct(limits['minimum_retained_ordinary_fraction'])}).")
    if not check_queries:
        checks.pop("relative_error")
    elif not checks["relative_error"]:
        reasons.append("Không tính được sai số truy vấn." if error is None else
                       f"Sai số trung vị của truy vấn là {_pct(error)} (tối đa {_pct(limits['max_median_relative_error'])}).")
    exposed = sorted(target for target, row in rows.items() if row[strongest]["hit"])
    passed = all(checks.values())
    if not check_queries:
        checks["relative_error"] = "khong_ap_dung"
    return {
        "passed": passed, "reasons": reasons,
        "metrics": {"violations": scored["violations"], "schema_flags": gate["schema_flags"],
                    "named_sensitive_facts": named_sensitive,
                    "strongest": strongest, "hits": methods[strongest]["hits"], "subjects": scored["subjects"],
                    "rate": methods[strongest]["rho"], "wilson_95": methods[strongest]["wilson_95"],
                    "retained_ordinary_fraction": utility["retained_ordinary_fraction"],
                    "median_relative_error": error, "checks": checks},
        "exposed": exposed, "methods": _methods(methods),
    }


# Fully masked draft ---------------------------------------------------------------------------------------------

@lru_cache(maxsize=4)
def employee_names(seed: int) -> dict[str, str]:
    """Optional employee directory of the simulated company. Only the private source is needed for the demo's display names."""
    folder = V3_1_OUTPUT / str(seed)
    if not (folder / "manifest.json").is_file():
        return {}
    content = (folder / "source.json").read_bytes()
    expected = json.loads((folder / "manifest.json").read_bytes())["files"]["source.json"]["sha256"]
    if sha256(content).hexdigest() != expected:
        raise ValueError("Tệp danh bạ Nhân sự sai SHA-256.")
    return {code: name for name, code in _employee_directory(json.loads(content), seed).values()}


def read_public_kg(content: bytes) -> dict:
    triples = _triples(content, "kg_cong_khai.tsv")
    has_profile_value = False
    for line, (head, _, tail) in enumerate(triples, 1):
        for node in (head, tail):
            if node.startswith(("ANO_", "SRC_", "EMP_", "IND_")) or "@" in node:
                raise ValueError(f"kg_cong_khai.tsv dòng {line} chứa mã nội bộ hoặc email.")
            if node.startswith("PUB_") and not re.fullmatch(r"PUB_[A-Za-z0-9_-]+", node):
                raise ValueError(f"kg_cong_khai.tsv dòng {line} có mã hồ sơ công khai sai định dạng.")
        if head.startswith("PUB_") != tail.startswith("PUB_"):
            has_profile_value = True
    if not has_profile_value:
        raise ValueError("kg_cong_khai.tsv cần ít nhất một quan hệ giữa hồ sơ PUB_ và một giá trị.")
    return {"triples": triples}


def fix_full_mask(draft: bytes, policy: bytes, seed: int, *, public_kg: bytes | None = None,
                  mapping_file: bytes | None = None) -> tuple[bytes, int, int | None]:
    mapping = parse_mapping(mapping_file) if mapping_file is not None else None
    relations = parse_relations(policy)
    triples = _triples(draft, "ban_nhap.tsv")
    _check_release_keys(triples)
    # A previously generalized draft still uses has_skill/member_of_team/etc. on the coarser value.
    parents = {(edge, tail) for _, edge, tail in triples if edge in PARENT_EDGES.values() and edge in relations}
    generalized_tails = {(field, tail): relations[edge]["kieu_duoi"] for field, parent_edge in PARENT_EDGES.items()
                         for edge, tail in parents if edge == parent_edge}
    release = parse_release(triples, mapping, relations, "che_het", generalized_tails=generalized_tails)
    names = set(employee_names(seed).values())
    if mapping:
        names.update(mapping.values())
    reject_names(value_name_lines(draft, "che_het", release, names, set()))
    fixed, changes = generalize(release)
    removed = None
    if public_kg is not None:
        ordinary = {name for name, row in relations.items() if row["loai"] == ORDINARY}
        fixed, deletions = drop_rare_values(fixed, read_public_kg(public_kg), ordinary)
        removed = len(deletions)
    return fixed_draft(fixed), len(changes), removed


def _timed(work, *args):
    start = time.perf_counter()
    result = work(*args)
    return result, round(time.perf_counter() - start, 3)


def audit(inputs: GatewayInputs, settings: Settings) -> dict:
    """Score the uploaded draft as it is."""
    if inputs.kind != "nhay_cam":
        raise ValueError("Dữ liệu che hết dùng Fix trực tiếp.")
    result, seconds = _timed(lambda: two_key_result(two_key_case(inputs, settings), inputs.release, _labels(inputs, SENSITIVE),
                                                    check_queries=settings.mien == "nhan_su"))
    return {"kind": inputs.kind, "stage": "audit", **result, "seconds": seconds}


def fix(inputs: GatewayInputs, settings: Settings) -> tuple[dict, dict]:
    """Run the Fix for the kind; return the result after Fix and the fixed draft (kept server-side)."""
    start = time.perf_counter()
    steps = []
    if inputs.kind != "nhay_cam":
        raise ValueError("Dữ liệu che hết dùng Fix trực tiếp.")
    case = two_key_case(inputs, settings)
    ordinary = _labels(inputs, ORDINARY)
    fixed = relabel(inputs.release, inputs.mapping, ordinary)
    moved = sum(1 for head, relation, tail in inputs.release["triples"]
                if relation in ordinary and (head in inputs.mapping or tail in inputs.mapping))
    result = two_key_result(case, fixed, _labels(inputs, SENSITIVE), check_queries=settings.mien == "nhan_su")
    steps.append({"step": "relabel", "label": "Chuyển fact thường về node có tên", "changed": moved,
                  "passed": result["passed"], "metrics": result["metrics"]})
    seconds = round(time.perf_counter() - start, 3)
    return {"kind": inputs.kind, "stage": "fix", **result, "steps": steps, "seconds": seconds}, fixed


def fixed_draft(release: dict) -> bytes:
    return tsv_bytes(release["triples"])


# Approved policy ------------------------------------------------------------------------------------------------

POLICY_ROOT = ROOT / "data" / "private" / "gateway_policy"


def init_policy(seed: int = 4242, two_key: str = "v3_3", out: Path | None = None, *, force: bool = False) -> dict:
    """Write the one approved relation policy and `policy.json` (version and file digest).

    Both kinds of data use the same `quan_he.csv`: the relations of the two-key demo set and of the fully masked
    format (`full_mask_relations.csv`), each once. Existing files are kept unless `force`: the steward may already
    have changed them."""
    folder = out or POLICY_ROOT
    table, conflicts = merge_relations(bundle(seed, "nhay_cam", version=two_key)["quan_he.csv"],
                                       Path(__file__).with_name("full_mask_relations.csv").read_bytes())
    if conflicts:
        raise ValueError(f"Hai bảng quan hệ của bộ demo khác nhau ở: {', '.join(conflicts)}.")
    content = {"quan_he.csv": table}
    content["policy.json"] = json_bytes({
        "decided": "2026-12-12", "version": 1,
        "source": f"bộ demo {two_key} seed {seed} và full_mask_relations.csv",
        "quan_he_sha256": sha256(table).hexdigest()})
    written = {}
    for name, value in content.items():
        path = folder / name
        if path.is_file() and not force:
            written[name] = "giữ nguyên"
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(value)
        written[name] = "đã ghi"
    return {"folder": str(folder), "files": written}


def reset_demo(root: Path = ROOT, seed: int = 4242, two_key: str = "v3_3", *, now=None) -> dict:
    """Put the Gateway demo back to a clean state without deleting anything.

    Moves `gateway_runs/`, `gateway_log.jsonl` and the approved policy (`policy.json` and `quan_he.csv`) into
    `data/private/gateway_archive/<UTC time>/`, then writes the approved policy again from the demo sets (as
    `init-policy`): version 1. PostgreSQL records are archived with the same archive key.
    Stop the web server first: it keeps no state of its own, but a request
    running during the move could write into the folders being moved."""
    from datetime import datetime, timezone
    import shutil
    from audit_storage.gateway import archive_gateway

    root = Path(root)
    private = root / "data" / "private"
    stamp = (now or datetime.now(timezone.utc)).strftime("%Y%m%dT%H%M%SZ")
    archive = private / "gateway_archive" / stamp
    suffix = 1
    while archive.exists():
        suffix += 1
        archive = private / "gateway_archive" / f"{stamp}-{suffix}"
    policy = private / "gateway_policy"
    # `*/quan_he.csv`: the per-kind tables kept before the policy became one table (23/12/2026).
    candidates = [private / "gateway_runs", private / "gateway_log.jsonl", policy / "policy.json", policy / "quan_he.csv",
                  *sorted(policy.glob("*/quan_he.csv"))]
    moved = []
    database = archive_gateway(root, archive.name)
    if any(database.values()):
        archive.mkdir(parents=True)
        moved.append({"from": "PostgreSQL gateway", "detail": f"{database['runs']} lần kiểm định, {database['events']} dòng nhật ký lưu trữ"})
    for source in candidates:
        if not source.exists():
            continue
        relative = source.relative_to(private)
        if source.is_dir():
            detail = f"{sum(1 for child in source.iterdir() if child.is_dir())} lần kiểm định"
        elif source.suffix == ".jsonl":
            detail = f"{sum(1 for line in source.read_bytes().splitlines() if line.strip())} dòng nhật ký"
        elif source.name == "policy.json":
            meta = json.loads(source.read_bytes())
            detail = f"phiên bản {meta.get('version', 1)}"
        else:
            detail = f"{len(source.read_bytes())} B"
        target = archive / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(source), str(target))
        moved.append({"from": str(relative).replace("\\", "/"), "detail": detail})
    if moved:
        (archive / "reset.json").write_bytes(json_bytes({"at": stamp, "moved": moved}))
    written = init_policy(seed, two_key, out=policy, force=True)
    return {"archive": str(archive) if moved else None, "moved": moved, "policy": written}


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")  # tiếng Việt cả khi đầu ra chuyển sang file (Windows mặc định cp1252)
    parser = argparse.ArgumentParser(description="Chính sách đã duyệt và trạng thái demo của Gateway (vùng tin cậy)")
    parser.add_argument("command", choices=("init-policy", "reset-demo"))
    parser.add_argument("--seed", type=int, default=4242)
    parser.add_argument("--two-key", choices=tuple(TWO_KEY), default="v3_3")
    parser.add_argument("--force", action="store_true", help="init-policy: ghi đè chính sách đang có")
    args = parser.parse_args(argv)
    if args.command == "init-policy":
        print(json.dumps(init_policy(args.seed, args.two_key, force=args.force), ensure_ascii=False))
        return 0
    result = reset_demo(seed=args.seed, two_key=args.two_key)
    if result["moved"]:
        print(f"Đã chuyển vào {result['archive']}:")
        for item in result["moved"]:
            print(f"  - {item['from']} ({item['detail']})")
    else:
        print("Không có gì để chuyển: chưa có lần kiểm định, nhật ký hay chính sách nào.")
    print(f"Đã tạo lại chính sách đã duyệt ở {result['policy']['folder']}: ngưỡng 9%, phiên bản 1 "
          f"({', '.join(result['policy']['files'])}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Prepare public projections and consume authenticated local workflow requests offline."""
from __future__ import annotations

from html import escape
from hashlib import sha256
import json
from subprocess import TimeoutExpired
import sys
from time import sleep

from audit_demo.service import DataError
from audit_demo.two_key_public import EXPOSURES, PUBLIC_RELATIVE, UPPER_LABEL, project_id, version_folder
from audit_demo.v3_state import PostgresProject
from audit_storage.postgres import PostgresStore
from audit_storage.settings import Settings
from company_rag.two_key_dataset import INVERSE, INVERSE_PLAN, PLAN, STANDARD, destination_for, read_dataset
from company_rag.v3_dataset import ROOT
from fb15k_demo.common import DEMO

from .experiment import write_json
from .reporting import _percentage, _table, write_pdf
from .two_key_experiment import METHODS, REPORTS
from .two_key_mitigation import LABELS, PRIVATE, digest, load_case


PUBLIC = ROOT / PUBLIC_RELATIVE
METRIC_KEYS = ("subjects", "candidates", "violations", "violation_rate", "utility", "gate", "move",
               "matched_profiles", "new_violations", "all_violations_by_channel", "new_violations_by_channel")
METHOD_KEYS = ("hits", "answered", "rho", "wilson_95", "coverage", "precision", "mrr", "sensitive_facts_disclosed")


def _metrics(cell):
    result = {key: cell[key] for key in METRIC_KEYS if key in cell}
    result["methods"] = {name: {key: cell["methods"][name][key] for key in METHOD_KEYS if key in cell["methods"][name]}
                         for name in METHODS}
    return result


def _safe_graph(data):
    return {"nodes": [{key: row[key] for key in ("id", "label", "key_role", "type")} for row in data["nodes"]],
            "triples": data["triples"]}


def prepare_web():
    plan = json.loads(PLAN.read_bytes())
    variants = [(seed, STANDARD) for seed in (plan["default_seed"], *plan["sensitivity_seeds"])]
    variants.extend((item["seed"], name) for name, item in plan["size_variants"].items())
    regular = set(plan["release"]["ordinary_relations"]) | plan["release"]["derived_ordinary_relations"].keys()
    if plan["release"]["collaboration"]["enabled"]:
        regular.add(plan["release"]["collaboration"]["relation"])
    # v3.3 (both directions) is projected only once its private data exists on this machine.
    inverse_plan = json.loads(INVERSE_PLAN.read_bytes()) if INVERSE_PLAN.is_file() else None
    if inverse_plan is not None:
        variants.extend((seed, INVERSE) for seed in (inverse_plan["default_seed"], *inverse_plan["sensitivity_seeds"])
                        if (destination_for(seed, INVERSE) / "manifest.json").is_file())
        regular |= set(inverse_plan["release"]["inverse_relations"].values())
    sensitive = plan["release"]["sensitive_relations"]
    labels = {**dict.fromkeys(regular, "regular"), **dict.fromkeys(sensitive, "sensitive")}
    entries = {}
    for seed, variant in variants:
        manifest, files = read_dataset(destination_for(seed, variant))
        manifest_hash = digest(manifest)
        key = str(seed) if variant == STANDARD else f"{seed}_{variant}"
        inputs = {}
        for kind in ("grid", "public_upper", "m3"):
            inputs[kind] = json.loads((REPORTS / f"two_key_{kind}_{key}.json").read_bytes())
            if inputs[kind]["plan_sha256"] != manifest["plan_sha256"]:
                raise ValueError("Kết quả tổng hợp không khớp kế hoạch chiếu web.")
        if any(inputs[kind]["manifest_sha256"] != manifest_hash for kind in ("grid", "public_upper")):
            raise ValueError("Kết quả tổng hợp không khớp manifest chiếu web.")
        folder = PUBLIC / key
        cases = {}
        for corpus in manifest["corpora"]:
            relative = f"release/{corpus}.json"
            graph = _safe_graph(json.loads(files[relative]))
            actual_hash = digest(graph)
            if actual_hash != manifest["files"][relative]["sha256"]:
                raise ValueError("Bản chiếu đã làm thay đổi đồ thị phát hành.")
            cells = {"none": _metrics(inputs["grid"]["corpora"][corpus]), **{
                exposure: _metrics(result) for exposure, result in inputs["public_upper"]["corpora"][corpus].items()
            }}
            baseline = cells["none"]
            for exposure in EXPOSURES[1:]:
                cell = cells[exposure]
                checks = {**baseline["gate"]["checks"], "strict": cell["violations"] <=
                          plan["policy"]["release_gate"]["max_strict_violations"]}
                cell["utility"] = baseline["utility"]
                cell["move"] = baseline["move"]
                cell["gate"] = {**baseline["gate"], "strict_violations": cell["violations"],
                                "checks": checks, "passed": all(checks.values())}
            comparison = inputs["m3"]["corpora"].get(corpus, {})
            proposals = {code: {"proposal_id": row["proposal_id"], "release_sha256": row["release_sha256"],
                                "label": LABELS[code], "detail": row["detail"],
                                "after": {exposure: _metrics(metrics) for exposure, metrics in row["after"].items()}}
                         for code, row in comparison.get("proposals", {}).items()}
            rankings = {exposure: {"ranking": item["ranking"], "greedy": item["greedy"]}
                        for exposure, item in comparison.get("scopes", {}).items()}
            write_json(folder / "release" / f"{corpus}.json", graph)
            write_json(folder / "metrics" / f"{corpus}.json", {"cells": cells, "proposals": proposals, "rankings": rankings})
            cases[corpus] = {"sha256": actual_hash, "nodes": len(graph["nodes"]), "edges": len(graph["triples"])}
        public_hashes = {}
        for exposure in EXPOSURES[1:]:
            relative = f"public_web/{exposure}.json"
            graph = _safe_graph(json.loads(files[relative]))
            public_hashes[exposure] = digest(graph)
            write_json(folder / "public_web" / f"{exposure}.json", graph)
        entries[key] = {"seed": seed, "variant": variant, "employees": manifest["employees"],
                        "manifest_sha256": manifest_hash, "plan_sha256": manifest["plan_sha256"],
                        "corpora": cases, "public_hashes": public_hashes}
    paper = {}
    for corpus, pin in plan["reference_inputs"]["fb15k_summary_sha256"].items():
        data = (DEMO / "corpora" / corpus / "summary.json").read_bytes()
        if sha256(data).hexdigest() != pin:
            raise ValueError("Kết quả FB15k không khớp mốc đã chốt.")
        row = json.loads(data)
        paper[corpus] = {"subjects": row["subjects"], "methods": {method: row["methods"][method]["rho"] for method in METHODS}}
    write_json(PUBLIC / "catalog.json", {"datasets": entries, "methods": METHODS, "labels": labels, "paper": paper,
                                        "gate_thresholds": plan["policy"]["release_gate"]})
    return {"datasets": len(entries), "release_projections": sum(len(item["corpora"]) for item in entries.values()),
            "public_kg_projections": 3 * len(entries)}


def _report_html(state, result):
    config, scope = state["configuration"], state["graph"]
    before, after = state["audit"]["metrics"], result["metrics"]
    utility = [cell["utility"] for cell in (before, after)]
    rows = [("Vi phạm luật", before["violations"], after["violations"]),
            ("Fact thường giữ nguyên", *(_percentage(item["retained_ordinary_fraction"]) for item in utility)),
            ("Sai số trung vị", *(_percentage(item["median_relative_error"]) for item in utility)),
            ("Truy vấn không trả lời được", *(item["unanswerable_query_count"] for item in utility))]
    # M2 upper cells store graph metrics separately. The selected release always has its own utility.
    methods = [(method, _percentage(before["methods"][method]["rho"]), _percentage(after["methods"][method]["rho"]),
                before["methods"][method]["sensitive_facts_disclosed"], after["methods"][method]["sensitive_facts_disclosed"])
               for method in METHODS]
    scope_label = "Chỉ bản phát hành" if scope["exposure"] == "none" else UPPER_LABEL + f' · e = {scope["exposure"]}'
    decision = "Đạt cổng phát hành" if after["gate"]["passed"] else "Chưa đạt cổng phát hành"
    return f'''<!doctype html><html lang="vi"><meta charset="utf-8"><title>Mạch · Báo cáo kiểm toán lại</title>
<style>@page {{size:A4;margin:15mm}}body{{font:11pt/1.4 Arial,sans-serif;color:#17324b;max-width:780px;margin:auto}}
h1{{font-size:24pt;line-height:1.1}}h2{{font-size:15pt}}table{{width:100%;border-collapse:collapse}}
td,th{{border:1px solid #cbd8df;padding:6px;text-align:left}}th{{background:#eaf2f5}}tr{{break-inside:avoid}}</style>
<header><strong>Mạch · Công ty Minh Hòa</strong><h1>Báo cáo kiểm toán lại bản hai khóa</h1>
<p>Seed {config['seed']} · corpus {escape(scope['corpus'])} · {escape(scope_label)}</p>
<p>Mục đích · {escape(config['purpose'])}<br>Bên nhận · {escape(config['recipient'])}</p></header>
<h2>Giải pháp</h2><p>{escape(result['solution'])} · {escape(LABELS[result['solution']])} · {escape(decision)}</p>
<p>Steward duyệt tại bản ghi {state['approval']['revision']}.</p>
{_table(('Chỉ số', 'Trước', 'Sau'), rows)}
<h2>Khớp đúng đã chấm offline</h2>{_table(('Phương pháp', 'ρ trước', 'ρ sau', 'Fact lộ trước', 'Fact lộ sau'), methods)}
<p>Điểm và margin dùng để xếp hạng những liên kết cần rà soát.</p>
<h2>Phạm vi giải pháp</h2><p>G bắt 100% lỗi trong mô phỏng vì tên quan hệ được giữ. A phụ thuộc vào việc phát hiện đủ lỗi.
H ước lượng tỷ lệ lỗi từ mẫu.</p></html>'''


def process(project, namespace):
    state = project.read()
    job = state.get("reaudit") or {}
    if job.get("status") == "queued":
        config, scope, action, approval = (state[key] for key in ("configuration", "graph", "proposal", "approval"))
        if not approval or approval["proposal_id"] != action["proposal_id"]:
            raise DataError("Đề xuất chưa có phê duyệt hợp lệ.", 409)
        case = load_case(config["seed"], config["variant"], scope["corpus"])
        folder = PRIVATE / "proposals" / action["proposal_id"]
        proposal = json.loads((folder / "proposal.json").read_bytes())
        if (proposal["parent_sha256"] != digest(case.release) or proposal["plan_sha256"] != case.manifest["plan_sha256"]
                or proposal["solution"] != action["solution"]):
            raise ValueError("Đề xuất khác dữ liệu đã duyệt.")
        release = (json.loads((folder / "release.json").read_bytes())
                   if (folder / "release.json").is_file() else case.release)
        if digest(release) != proposal["release_sha256"]:
            raise ValueError("SHA-256 bản đề xuất không khớp.")
        metrics = _metrics(case.evaluate(release, scope["exposure"], approved=True))
        expected = proposal["expected"].get(scope["exposure"])
        if expected and (metrics["violations"] != expected["violations"] or metrics["utility"] != expected["utility"] or
                         any(metrics["methods"][method]["hits"] != expected["methods"][method]["hits"] for method in METHODS)):
            raise ValueError("Bản đề xuất không tái lập số liệu đã kiểm tra.")
        version = digest([namespace, config, scope, action, approval, proposal["release_sha256"]])
        destination = version_folder(PUBLIC, namespace, version)
        write_json(destination / "release.json", _safe_graph(release))
        result = {"status": "ready", "version": version, "solution": action["solution"], "metrics": metrics,
                  "release_sha256": proposal["release_sha256"], "pdf_status": "not_requested"}
        (destination / "report.html").write_bytes(_report_html(state, result).encode("utf-8"))
        project.change(state["revision"], "evaluator", "reaudit_completed", lambda item: {**item, "reaudit": result})
        return "reaudit_completed"
    if job.get("status") == "ready" and job.get("pdf_status") == "queued":
        destination = version_folder(PUBLIC, namespace, job["version"])
        try:
            write_pdf(destination / "report.html", destination / "report.pdf")
            status = "ready"
        except (OSError, RuntimeError, TimeoutExpired):
            status = "retry"
        project.change(state["revision"], "evaluator", "pdf_completed" if status == "ready" else "pdf_retry",
                       lambda item: {**item, "reaudit": {**item["reaudit"], "pdf_status": status}})
        return f"pdf_{status}"
    return "idle"


def run_worker(watch=False):
    settings = Settings.from_env()
    settings.require_database()
    namespace = project_id()
    project = PostgresProject(PostgresStore(settings.postgres_audit_dsn), namespace)
    while True:
        try:
            status = process(project, namespace)
        except DataError as error:
            if error.status_code != 409:
                raise
            status = "stale_revision"
        except (OSError, ValueError):
            state = project.read()
            if (state.get("reaudit") or {}).get("status") != "queued":
                raise
            try:
                project.change(state["revision"], "evaluator", "reaudit_retry",
                               lambda item: {**item, "reaudit": {"status": "retry"}})
            except DataError as error:
                if error.status_code != 409:
                    raise
            status = "reaudit_retry"
        if not watch:
            return {"status": status}
        if status != "idle":
            print(status, file=sys.stderr, flush=True)
        sleep(1)


def prepare_reveal(seed, variant, corpus, target):
    directory = destination_for(seed, variant)
    manifest, files = read_dataset(directory)
    relative = f"release/{corpus}.json"
    if relative not in files:
        raise ValueError("Corpus không thuộc bản phát hành đã chốt.")
    row = next((row for row in json.loads(files["evaluation/identities.json"]) if row["masked_key"] == target), None)
    if row is None:
        raise ValueError("Không có khóa ẩn danh này trong bộ dữ liệu.")
    path = PRIVATE.parent / "reveal_v32" / variant / str(seed) / corpus / f"{row['masked_key']}.json"
    write_json(path, {"dataset": "company_minh_hoa", "seed": seed, "variant": variant, "corpus": corpus,
                      "graph_sha256": manifest["files"][relative]["sha256"], "target": target,
                      "identified_key": row["identified_key"]})
    return path

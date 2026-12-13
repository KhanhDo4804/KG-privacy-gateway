"""Two-key company routes. All graph and metric inputs are published projections."""
from collections import Counter, defaultdict
from pathlib import Path
from threading import Lock
from typing import Literal

from fastapi import APIRouter, Query, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import Field

from .auditoring import AUDIT_SEED, audit_run, run_auditoring_worker
from .service import DataError, edge_id, relation_label
from .two_key_public import CORPORA, EXPOSURES, PUBLIC_RELATIVE, UPPER_LABEL, project_id, read_checked, version_folder
from .v3 import Change, NODE_COLUMNS, EDGE_COLUMNS, _csv, role
from .v3_state import MemoryProject, PostgresProject, initial_state


INTERNAL = ("steward", "auditor", "evaluator")
RELATION_LABELS = {"leads_project": "Trưởng dự án", "heads_department": "Trưởng phòng", "leads_team": "Trưởng nhóm",
                   "graduated_year": "Năm tốt nghiệp", "works_in_city": "Thành phố làm việc",
                   "collaborates_with": "Cộng tác", "has_medical_condition": "Nhóm bệnh",
                   "receives_treatment": "Điều trị", "has_disability_status": "Tình trạng khuyết tật",
                   "salary_band": "Dải lương"}


class Configure(Change):
    dataset: str = Field(max_length=30)
    purpose: str = Field(min_length=1, max_length=250)
    recipient: str = Field(min_length=1, max_length=160)


class Scope(Change):
    corpus: str
    exposure: str = "none"


class Proposal(Change):
    solution: str = Field(pattern=r"^[A-EG-K]$")


class CsvPreview(Scope):
    nodes: str = Field(max_length=1_000_000)
    triples: str = Field(max_length=8_000_000)


def _label(name):
    return RELATION_LABELS.get(name) or relation_label(name)


def _require(condition, message, status=409):
    if not condition:
        raise DataError(message, status)


def _graph_view(release, public, labels, focus=None):
    release_nodes = {row["id"]: row for row in release["nodes"]}
    public_nodes = {row["id"]: row for row in public["nodes"]}
    nodes = public_nodes | release_nodes
    masked = {key for key, row in release_nodes.items() if row["key_role"] == "masked"}
    # G flags are observable schema checks. No scored results enter graph construction.
    release_edges = set(map(tuple, release["triples"]))
    public_edges = set(map(tuple, public["triples"]))
    flagged = {edge for edge in release_edges if labels.get(edge[1]) == "regular" and masked.intersection((edge[0], edge[2]))}
    flagged_degree = Counter(key for head, _, tail in flagged for key in {head, tail} & masked)
    targets = sorted(masked, key=lambda key: (-flagged_degree[key], key))
    if focus is not None and focus not in masked:
        raise DataError("Mã đã masking không thuộc bản phát hành.", 404)
    target = focus or targets[0]
    connected = defaultdict(list)
    for edge in sorted(release_edges | public_edges):
        for node in (edge[0], edge[2]):
            connected[node].append(edge)
    ordered = sorted(connected[target], key=lambda edge: (edge not in flagged, edge))
    extra = sorted({node for head, _, tail in ordered for node in (head, tail)} - {target},
                   key=lambda node: (len(connected[node]), node))

    def context_priority(edge):
        kind = {nodes[key]["type"] for key in (edge[0], edge[2])}
        return (not kind.intersection({"employee", "public_person"}), edge not in public_edges,
                edge[0] in masked or edge[2] in masked, edge)

    for node in extra[:18]:
        for edge in sorted(connected[node], key=context_priority)[:10]:
            if edge not in ordered:
                ordered.append(edge)
    all_edges = ordered[:160]
    subset = {target} | {key for head, _, tail in all_edges for key in (head, tail)}

    def node_role(row):
        if row["id"] in masked:
            return "masked"
        if row["type"] == "public_person":
            return "public"
        if row["key_role"] == "identified":
            return "candidate"
        return "context"

    rendered_nodes = [{"id": key, "label": nodes[key]["label"], "type": nodes[key]["type"], "role": node_role(nodes[key])}
                      for key in sorted(subset)]
    rendered_edges = [{"id": edge_id(edge), "source": head, "target": tail, "relation": relation,
                       "label": _label(relation), "misfiled": edge in flagged, "sensitive": labels.get(relation) == "sensitive",
                       "side": "shared" if edge in release_edges and edge in public_edges else
                       "release" if edge in release_edges else "public"}
                      for edge in all_edges for head, relation, tail in (edge,)]
    return {"focus": target, "targets": targets, "schema_flags": len(flagged), "focus_flags": flagged_degree[target],
            "graph": {"nodes": rendered_nodes, "edges": rendered_edges},
            "graph_counts": {"shown_nodes": len(subset), "shown_edges": len(all_edges),
                             "truncated": len(all_edges) < len(release_edges | public_edges)}}


class Workspace:
    def __init__(self, service):
        self.root = Path(service.root) / PUBLIC_RELATIVE
        self.namespace = project_id()
        self.project = PostgresProject(service.public_store, self.namespace) if hasattr(service, "public_store") else MemoryProject()

    def catalog(self):
        return read_checked(self.root, "catalog.json")

    def case(self, state, corpus=None, exposure=None):
        config = state.get("configuration")
        _require(config, "Hãy cấu hình dự án trước.")
        scope = state.get("graph") or {}
        corpus = corpus or scope.get("corpus")
        exposure = exposure or scope.get("exposure", "none")
        identity = self.catalog()["datasets"].get(config["dataset"])
        _require(identity and identity["manifest_sha256"] == config["manifest_sha256"], "Dữ liệu đã thay đổi. Hãy lưu lại cấu hình.")
        _require(corpus in CORPORA and corpus in identity["corpora"] and exposure in EXPOSURES,
                 "Corpus hoặc mức phơi bày không hợp lệ.", 422)
        return config["dataset"], identity, corpus, exposure

    def metrics(self, state, corpus=None, exposure=None):
        dataset, _, corpus, exposure = self.case(state, corpus, exposure)
        published = read_checked(self.root, f"{dataset}/metrics/{corpus}.json")
        return published, published["cells"][exposure]

    def release(self, state, corpus=None, exposure=None):
        dataset, identity, corpus, exposure = self.case(state, corpus, exposure)
        graph = read_checked(self.root, f"{dataset}/release/{corpus}.json", identity["corpora"][corpus]["sha256"])
        return graph, dataset, identity, exposure

    def report_folder(self, result):
        return version_folder(self.root, self.namespace, result["version"])


def create_two_key_router(service, ensure_local, ensure_offline_auditoring):
    workspace = Workspace(service)
    router = APIRouter(prefix="/api/two-key")
    auditoring_lock = Lock()

    def access(request, *roles):
        ensure_local(request)
        return role(request, *roles)

    def changed(request, payload, action, update, allowed=("steward",)):
        actor = access(request, *allowed)
        return workspace.project.change(payload.revision, actor, action, update)

    @router.get("/over-masking")
    def over_masking(request: Request, corpus: str = Query("05", max_length=12)):
        access(request, *INTERNAL)
        from .over_masking import over_masking_preview

        result = over_masking_preview(workspace.root, workspace.catalog(), corpus)
        result["can_apply"] = request.app.state.offline_auditoring
        return JSONResponse(result, headers={"Cache-Control": "no-store"})

    @router.post("/over-masking/apply")
    def apply_over_masking(request: Request, corpus: Literal["05", "10", "15"]):
        ensure_offline_auditoring(request)
        role(request, *INTERNAL)
        from risk_engine.two_key_auditoring import read_working_release
        from risk_engine.two_key_policy import masked_ordinary_edges

        root = Path(service.root)
        with auditoring_lock:
            run_auditoring_worker(root, "audit-over-masking", corpus)
            try:
                catalog = workspace.catalog()
                working = read_working_release(root, AUDIT_SEED, catalog)
                release = working["corpora"][corpus]
                if release["graph_sha256"] != release["parent_sha256"]:
                    raise ValueError("The selected working corpus does not match its MOVE scenario")
                ordinary = {relation for relation, label in catalog["labels"].items() if label == "regular"}
                moved = len(masked_ordinary_edges(release["graph"], ordinary))
            except (DataError, KeyError, TypeError, ValueError) as error:
                raise DataError("Đồ thị đang dùng chưa khớp với kịch bản Over-masking.", 503) from error
        return JSONResponse({"corpus": corpus, "moved_triples": moved}, headers={"Cache-Control": "no-store"})

    @router.get("/over-masking-full")
    def over_masking_full(request: Request):
        """Merge the fully masked release with the public KG and list matched edges for a few masked keys."""
        access(request, *INTERNAL)
        from .full_mask_public import full_mask_match

        try:
            result = full_mask_match(workspace.root, workspace.catalog())
        except DataError:
            raise
        except (OSError, ValueError, KeyError) as error:
            raise DataError("Không gộp được bản che hết với KG công khai.", 503) from error
        return JSONResponse(result, headers={"Cache-Control": "no-store"})

    @router.post("/auditoring")
    def auditoring(request: Request):
        access(request, *INTERNAL)
        with auditoring_lock:
            catalog = workspace.catalog()
            if request.app.state.offline_auditoring:
                ensure_offline_auditoring(request)
                from risk_engine.two_key_auditoring import read_working_release
                from .offline_auditoring import read_current_audit

                root = Path(service.root)
                try:
                    current = read_working_release(root, AUDIT_SEED, catalog)
                except (DataError, KeyError, TypeError, ValueError) as error:
                    raise DataError("Bản dữ liệu đang dùng đã thay đổi. Hãy bấm Fix để tạo lại bản đã sửa.", 409) from error
                if current is not None:
                    run_auditoring_worker(root, "audit-current")
                    try:
                        result = read_current_audit(root, workspace.catalog(), current)["summary"]
                    except (DataError, KeyError, TypeError, ValueError) as error:
                        raise DataError("Kết quả kiểm toán không khớp dữ liệu đang dùng.", 503) from error
                    return JSONResponse(result, headers={"Cache-Control": "no-store"})

            result = audit_run(workspace.root, catalog)
        return JSONResponse(result, headers={"Cache-Control": "no-store"})

    @router.post("/auditoring/fix")
    def auditoring_fix(request: Request):
        ensure_offline_auditoring(request)
        role(request, *INTERNAL)
        from risk_engine.two_key_auditoring import read_working_release

        root = Path(service.root)
        with auditoring_lock:
            run_auditoring_worker(root, "audit-fix")
            try:
                if read_working_release(root, AUDIT_SEED, workspace.catalog()) is None:
                    raise ValueError("The repair worker did not save a working release")
            except (DataError, KeyError, TypeError, ValueError) as error:
                raise DataError("Kết quả Fix chưa khớp với các corpus hiện tại.", 503) from error
        return JSONResponse({"status": "ready"}, headers={"Cache-Control": "no-store"})

    @router.get("/walkthrough")
    def walkthrough(request: Request):
        """Read-only case study from the published standard release and reviewed aggregates."""
        access(request, *INTERNAL)
        catalog = workspace.catalog()
        seed = "4242"
        entry = catalog["datasets"].get(seed)
        _require(entry and all(key in entry["corpora"] for key in ("00", "15")),
                 "Chưa có bản chiếu ca công ty giả lập 4242.", 503)
        project_counts = {}
        example = None
        for corpus in ("00", "15"):
            graph = read_checked(workspace.root, f"{seed}/release/{corpus}.json", entry["corpora"][corpus]["sha256"])
            roles = {node["id"]: node["key_role"] for node in graph["nodes"]}
            members = {head for head, relation, tail in graph["triples"]
                       if relation == "works_on_project" and tail == "PROJ_01"}
            grouped = Counter(roles[member] for member in members)
            project_counts[corpus] = {"named": grouped["identified"], "masked": grouped["masked"]}
            if corpus == "15":
                overview = {"seed": int(seed), "nodes": len(graph["nodes"]), "triples": len(graph["triples"]),
                            "scope": {kind: sorted(key for key, label in catalog["labels"].items() if label == kind)
                                      for kind in ("regular", "sensitive")}}
                sample = min((member for member in members if roles[member] == "masked"), default=None)
                if sample:
                    sensitive = {relation for head, relation, tail in graph["triples"]
                                 if sample in (head, tail) and catalog["labels"].get(relation) == "sensitive"}
                    example = {"key": sample, "sensitive_relations": sorted(sensitive)}
        metrics = read_checked(workspace.root, f"{seed}/metrics/15.json")
        cases = {"draft": metrics["cells"]["none"]}
        for solution in ("A", "B"):
            cases[solution] = metrics["proposals"][solution]["after"]["none"]
        return {"project": "PROJ_01", "subjects": entry["employees"], "overview": overview,
                "counts": project_counts, "example": example,
                "thresholds": catalog["gate_thresholds"],
                "results": {key: {"violations": cell["violations"],
                                  "retained": cell["utility"]["retained_ordinary_fraction"],
                                  "error": cell["utility"]["median_relative_error"],
                                  "technical": all(value for check, value in cell["gate"]["checks"].items()
                                                   if check != "approval")}
                            for key, cell in cases.items()}}

    @router.get("/project")
    def project(request: Request):
        access(request, *INTERNAL)
        catalog = workspace.catalog()
        return {"project": workspace.namespace, "state": workspace.project.read(), "datasets": catalog["datasets"], "methods": catalog["methods"],
                "relations": {key: {"classification": value, "label": _label(key)} for key, value in catalog["labels"].items()},
                "paper": catalog["paper"], "gate_thresholds": catalog["gate_thresholds"]}

    @router.post("/configure")
    def configure(request: Request, payload: Configure):
        def update(state):
            dataset = workspace.catalog()["datasets"].get(payload.dataset)
            _require(dataset and payload.purpose.strip() and payload.recipient.strip(), "Thông tin cấu hình không hợp lệ.", 422)
            job = state.get("reaudit") or {}
            _require(job.get("status") != "queued" and job.get("pdf_status") != "queued", "Đang có tác vụ kiểm toán.")
            return {**initial_state(), "revision": state["revision"], "configuration": {
                "dataset": payload.dataset, "seed": dataset["seed"], "variant": dataset["variant"],
                "manifest_sha256": dataset["manifest_sha256"], "purpose": payload.purpose.strip(), "recipient": payload.recipient.strip()}}
        return changed(request, payload, "configured", update)

    @router.post("/preview")
    def preview(request: Request, payload: CsvPreview):
        access(request, "steward")
        state = workspace.project.read()
        _require(state["revision"] == payload.revision, "Dự án đã thay đổi, hãy tải lại.")
        graph, _, _, _ = workspace.release(state, payload.corpus, payload.exposure)
        nodes = _csv(payload.nodes, NODE_COLUMNS, 8000)
        triples = _csv(payload.triples, EDGE_COLUMNS, 100000)
        expected = {tuple(row[column] for column in NODE_COLUMNS) for row in graph["nodes"]}
        incoming = {tuple(row[column] for column in NODE_COLUMNS) for row in nodes}
        edges = {tuple(row[column] for column in EDGE_COLUMNS) for row in triples}
        return {"received_nodes": len(nodes), "received_edges": len(triples), "matches":
                incoming == expected and edges == set(map(tuple, graph["triples"]))
                and len(nodes) == len(graph["nodes"]) and len(triples) == len(graph["triples"])}

    @router.post("/policy")
    def policy(request: Request, payload: Change):
        def update(state):
            _require(state["configuration"], "Hãy cấu hình dữ liệu trước.")
            entry = workspace.catalog()["datasets"][state["configuration"]["dataset"]]
            return {**state, "policy": {"approved": True, "plan_sha256": entry["plan_sha256"]}}
        return changed(request, payload, "policy_approved", update)

    @router.post("/build")
    def build(request: Request, payload: Scope):
        def update(state):
            _require(state["policy"], "Hãy duyệt bảng quan hệ trước.")
            job = state.get("reaudit") or {}
            _require(job.get("status") != "queued" and job.get("pdf_status") != "queued", "Đang có tác vụ kiểm toán.")
            _, identity, corpus, exposure = workspace.case(state, payload.corpus, payload.exposure)
            entry = identity["corpora"][corpus]
            return {**state, "graph": {**entry, "corpus": corpus, "exposure": exposure, "status": "ready"},
                    "audit": None, "proposal": None, "approval": None, "reaudit": None, "publication": None}
        return changed(request, payload, "graph_built", update, ("steward", "auditor"))

    @router.get("/graph")
    def graph(request: Request, target: str | None = Query(None, max_length=20),
              corpus: str | None = Query(None, max_length=20), exposure: str | None = Query(None, max_length=10)):
        """Read-only view. corpus/exposure preview another published projection without changing the project."""
        access(request, *INTERNAL)
        state = workspace.project.read()
        _require(state["graph"] or (corpus and state["policy"]), "Hãy dựng đồ thị trước.")
        release, dataset, identity, exposure = workspace.release(state, corpus, exposure)
        public = (read_checked(workspace.root, f"{dataset}/public_web/{exposure}.json", identity["public_hashes"][exposure])
                  if exposure != "none" else {"nodes": [], "triples": []})
        return {**_graph_view(release, public, workspace.catalog()["labels"], target),
                "corpus": corpus or state["graph"]["corpus"], "exposure": exposure}

    @router.get("/assessment")
    def assessment(request: Request):
        access(request, *INTERNAL)
        state = workspace.project.read()
        dataset, identity, corpus, exposure = workspace.case(state)
        published, cell = workspace.metrics(state)
        points = []
        for item in ("00", "05", "10", "15"):
            if item in identity["corpora"]:
                current = read_checked(workspace.root, f"{dataset}/metrics/{item}.json")["cells"][exposure]
                points.append({"corpus": item, "subjects": current["subjects"], "violations": current["violations"],
                               "violation_rate": current["violation_rate"], "methods": current["methods"]})
        return {"corpus": corpus, "exposure": exposure, "metrics": cell, "trend": points,
                "proposals": published["proposals"], "ranking": published["rankings"].get(exposure, {}),
                "context": UPPER_LABEL if exposure != "none" else "Chỉ bản phát hành theo bài báo"}

    @router.post("/audit")
    def audit(request: Request, payload: Change):
        def update(state):
            _require(state["graph"], "Hãy dựng đồ thị trước.")
            _require(state["audit"] is None, "Bản đồ thị này đã có kết quả kiểm toán.")
            _, summary = workspace.metrics(state)
            return {**state, "audit": {"status": "ready", "metrics": summary}}
        return changed(request, payload, "audit_recorded", update, INTERNAL)

    @router.post("/propose")
    def propose(request: Request, payload: Proposal):
        def update(state):
            _require(state["audit"], "Hãy ghi kết quả kiểm toán trước.")
            job = state.get("reaudit") or {}
            _require(job.get("status") != "queued" and job.get("pdf_status") != "queued", "Đang có tác vụ kiểm toán.")
            published, _ = workspace.metrics(state)
            row = published["proposals"].get(payload.solution)
            _require(row, "Giải pháp chưa được đánh giá trên corpus này.", 422)
            return {**state, "proposal": {"solution": payload.solution, "proposal_id": row["proposal_id"], "label": row["label"]},
                    "approval": None, "reaudit": None, "publication": None}
        return changed(request, payload, "mitigation_proposed", update, INTERNAL)

    @router.post("/approve-mitigation")
    def approve(request: Request, payload: Change):
        def update(state):
            _require(state["proposal"] and state["approval"] is None, "Cần một đề xuất đang chờ duyệt.")
            return {**state, "approval": {"proposal_id": state["proposal"]["proposal_id"],
                                          "role": "steward", "revision": state["revision"] + 1}}
        return changed(request, payload, "mitigation_approved", update)

    @router.post("/reaudit")
    def reaudit(request: Request, payload: Change):
        def update(state):
            _require(state["approval"] and (state["reaudit"] is None or state["reaudit"]["status"] == "retry"),
                     "Cần đề xuất đã duyệt và chưa kiểm toán lại.")
            return {**state, "reaudit": {"status": "queued"}}
        return changed(request, payload, "reaudit_requested", update, INTERNAL)

    @router.post("/print")
    def print_report(request: Request, payload: Change):
        def update(state):
            job = state.get("reaudit") or {}
            _require(job.get("status") == "ready" and job.get("pdf_status") in {"not_requested", "retry"},
                     "Cần kết quả kiểm toán lại để in PDF.")
            return {**state, "reaudit": {**job, "pdf_status": "queued"}}
        return changed(request, payload, "pdf_requested", update, INTERNAL)

    @router.get("/audit-log")
    def audit_log(request: Request):
        access(request, *INTERNAL)
        return {"events": workspace.project.log()}

    @router.get("/report/{format}")
    def report(request: Request, format: str):
        access(request, *INTERNAL)
        _require(format in {"html", "pdf"}, "Định dạng báo cáo không hợp lệ.", 404)
        job = workspace.project.read().get("reaudit") or {}
        _require(job.get("status") == "ready" and (format == "html" or job.get("pdf_status") == "ready"),
                 "Báo cáo chưa sẵn sàng.", 404)
        path = workspace.report_folder(job) / f"report.{format}"
        _require(path.is_file(), "Tệp báo cáo chưa sẵn sàng.", 404)
        return FileResponse(path, filename=f"cong-ty-hai-khoa.{format}", headers={"Cache-Control": "no-store"})

    @router.post("/publish")
    def publish(request: Request, payload: Change):
        def update(state):
            job = state.get("reaudit") or {}
            _require(state["approval"] and job.get("status") == "ready" and job["metrics"]["gate"]["passed"],
                     "Phiên bản chưa qua cổng phát hành.")
            _require(not state["publication"], "Phiên bản này đã phát hành.")
            return {**state, "publication": {"version": job["version"], "release_sha256": job["release_sha256"]}}
        return changed(request, payload, "release_published", update)

    @router.get("/release")
    def release(request: Request):
        access(request, "steward", "partner")
        publication = workspace.project.read().get("publication")
        _require(publication, "Chưa có bản phát hành được duyệt.", 404)
        graph = read_checked(workspace.report_folder(publication), "release.json", publication["release_sha256"])
        return {"version": publication["version"], "graph": graph}

    return router

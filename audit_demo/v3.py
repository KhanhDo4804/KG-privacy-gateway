"""Company audit endpoints backed by the public projections and project state."""
from __future__ import annotations

from collections import Counter
import csv
from datetime import datetime, timezone
from hashlib import sha256
import io
import json
from pathlib import Path
import re

from fastapi import APIRouter, Query, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field

from audit_storage.postgres import PostgresStorageError
from company_rag.v3_dataset import (
    EXPOSURE_LEVELS, REGULAR_RELATIONS, RELEASE_LEVELS, SENSITIVE_RELATIONS, graph_key, legacy_data_path,
    legacy_report_path,
)
from risk_engine.ablation import rank_proposals, required_relations
from risk_engine.experiment import V3_METHODS, input_hash
from risk_engine.mitigation import STRATEGIES
from risk_engine.risk_sources import read_sources
from risk_engine.utility import QUERY_LABELS, business_queries
from risk_engine.v3 import AssessmentGraph
from .service import DataError, edge_id, relation_label
from .v3_state import MemoryProject, PostgresProject


SEEDS = (4242, 7)
ROLES = {"steward", "auditor", "evaluator", "partner"}
NODE_COLUMNS = ("id", "label", "type", "key_role")
EDGE_COLUMNS = ("head", "relation", "tail")


class Change(BaseModel):
    model_config = ConfigDict(extra="forbid")
    revision: int = Field(ge=0)


class Configure(Change):
    seed: int
    purpose: str = Field(min_length=1, max_length=250)
    recipient: str = Field(min_length=1, max_length=160)
    csv_version: str | None = None
    purpose_queries: list[str] | None = Field(default=None, max_length=24)


class Policy(Change):
    labels: dict[str, str]


class Scope(Change):
    level: str = "L3"
    exposure: str = "mid"
    k: int = 2


class ProposalRequest(Change):
    strategy: str
    choice: str | None = Field(default=None, max_length=80, pattern=r"^[a-z0-9_-]+$")


class ClassificationRequest(Change):
    seed: int
    relation: str = Field(max_length=64)


class ExplanationRequest(Scope):
    seed: int
    target: str = Field(max_length=32)
    candidate: str = Field(max_length=32)
    method: str = Field(max_length=40)


class Preview(BaseModel):
    model_config = ConfigDict(extra="forbid")
    seed: int = 4242
    nodes: str = Field(max_length=250_000)
    triples: str = Field(max_length=1_200_000)


def role(request: Request, *allowed: str) -> str:
    selected = request.headers.get("x-mach-role", "auditor")
    if selected not in ROLES or selected not in allowed:
        raise DataError("Vai trò hiện tại không có quyền thực hiện thao tác này.", 403)
    return selected


def _read(path: Path) -> dict:
    try:
        return json.loads(path.read_bytes())
    except (OSError, ValueError):
        raise DataError("Cache v3 chưa sẵn sàng. Hãy chạy lưới đánh giá offline.", 503) from None


def _validate_scope(level, exposure, k):
    if level not in RELEASE_LEVELS or exposure not in EXPOSURE_LEVELS or k not in (1, 2, 3):
        raise DataError("Mức level, e hoặc k không hợp lệ.")


def _csv(text: str, columns: tuple[str, ...], limit: int) -> list[dict]:
    try:
        reader = csv.DictReader(io.StringIO(text.removeprefix("\ufeff")), strict=True)
        if tuple(reader.fieldnames or ()) != columns:
            raise DataError("Tên và thứ tự cột CSV phải khớp schema v3.")
        result = []
        for row in reader:
            if len(result) == limit or None in row or any(not value or len(value) > 100 for value in row.values()):
                raise DataError("Dòng CSV rỗng, sai số cột hoặc vượt giới hạn.")
            result.append(row)
        return result
    except csv.Error:
        raise DataError("Tệp CSV không phân tích được.") from None


class Workspace:
    def __init__(self, service):
        root = Path(service.root)
        self.root = legacy_data_path(root, "public", "company_v3_1")
        self.reports = legacy_report_path(root)
        self.graph_store = getattr(service, "graph_store", None)
        self.project = PostgresProject(service.public_store) if hasattr(service, "public_store") else MemoryProject()

    def folder(self, seed: int) -> Path:
        if seed not in SEEDS:
            raise DataError("Seed không thuộc bộ dữ liệu công ty giả lập v3.")
        return self.root / str(seed)

    def index(self, seed: int) -> dict:
        return _read(self.folder(seed) / "index.json")

    def policy(self, seed: int) -> dict:
        return _read(self.folder(seed) / "policy.json")

    def sources(self, state, seed, level, exposure):
        _validate_scope(level, exposure, 2)
        version = self.index(seed)["input_sha256"]
        analysis = read_sources(self.root, seed, version, level, exposure)
        if analysis is None:
            return {"status": "pending"}
        configuration = state.get("configuration") or {}
        scope = state.get("graph") or {}
        selected = configuration.get("purpose_queries") if configuration.get("seed") == seed else None
        queries = business_queries()
        if selected is None:
            selected = [query["id"] for query in queries]
        ranked = rank_proposals(analysis["ablation"], required_relations(queries, selected))
        eligible = (bool(state.get("audit")) and configuration.get("seed") == seed
                    and configuration.get("input_sha256") == version and scope.get("status") == "ready"
                    and (scope.get("level"), scope.get("exposure"), scope.get("k")) == (level, exposure, 2)
                    and not scope.get("version"))
        return {**analysis, "status": "ready", "eligible": eligible, "proposals": ranked}

    def graphs(self, seed: int, level: str, exposure: str, version: str | None = None) -> tuple[dict, dict]:
        _validate_scope(level, exposure, 2)
        folder = self.folder(seed)
        release = self.version(version) / "release.json" if version else folder / "release" / f"{level}.json"
        return _read(release), _read(folder / "public_web" / f"{exposure}.json")

    def version(self, value):
        if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value):
            raise DataError("Phiên bản phát hành sai định dạng.")
        return self.root / "versions" / value

    def release_file(self, version, expected_hash):
        path = self.version(version) / "release.json"
        try:
            digest = sha256(path.read_bytes()).hexdigest()
        except OSError:
            raise DataError("Tệp phiên bản chưa sẵn sàng.", 409) from None
        if digest != expected_hash:
            raise DataError("Nội dung bản phát hành không khớp phiên bản đã kiểm toán.", 409)
        return path

    def selected_version(self, seed, level, exposure, k):
        state = self.project.read()
        scope = state["graph"] or {}
        if (state["configuration"] or {}).get("seed") == seed and (scope.get("level"), scope.get("exposure"), scope.get("k")) == (level, exposure, k):
            return scope.get("version"), (state["policy"] or {}).get("labels")
        return None, None

    def cell(self, seed: int, level: str, exposure: str, k: int, version: str | None = None) -> tuple[dict, list]:
        _validate_scope(level, exposure, k)
        if version:
            derived = _read(self.version(version) / "audit.json")
            return derived["metrics"], derived["predictions"]
        index = self.index(seed)
        d = input_hash(index["input_sha256"], level, exposure, index["k"])
        data = _read(self.folder(seed) / "cells" / f"{level}-{exposure}.json")
        if data["input_sha256"] != d:
            raise DataError("Cache không khớp đầu vào của phiên bản đang chọn.", 409)
        metrics = self.project.metrics(seed, level, exposure, d, data["metrics"])
        return next(cell for cell in metrics if cell["k"] == k), data["predictions"]

    def versions(self, seed, level, exposure):
        version = self.index(seed)["input_sha256"]
        return graph_key(seed, version, "release", level), graph_key(seed, version, "public_web", exposure)

    def ready_graph(self, seed, payload: Scope, labels):
        _validate_scope(payload.level, payload.exposure, payload.k)
        output = {"level": payload.level, "exposure": payload.exposure, "k": payload.k}
        if labels != self.policy(seed)["relation_labels"]:
            return {**output, "status": "awaiting_evaluator"}
        release_key, public_key = self.versions(seed, payload.level, payload.exposure)
        if self.graph_store is not None:
            try:
                self.graph_store.read_graph(release_key)
                self.graph_store.read_graph(public_key)
            except (ValueError, RuntimeError):
                raise DataError("Hai snapshot đã chọn cần được nạp vào Neo4j.", 503) from None
        return {**output, "status": "ready", "graph_key": release_key, "public_graph_key": public_key}

    def preview(self, payload):
        nodes = _csv(payload.nodes, NODE_COLUMNS, 3000)
        edges = _csv(payload.triples, EDGE_COLUMNS, 30000)
        keys = {node["id"] for node in nodes}
        canonical = {node["id"]: node for node in self.graphs(payload.seed, "L3", "none")[0]["nodes"]}
        permitted = REGULAR_RELATIONS | SENSITIVE_RELATIONS | {
            "commune_in_province", "team_in_department", "department_in_branch",
            "branch_in_organization", "skill_in_group", "project_for_client",
        }
        if len(keys) != len(nodes) or any(node != canonical.get(node["id"]) for node in nodes):
            raise DataError("CSV có node lặp hoặc không thuộc danh mục mã v3 của seed đã chọn.")
        facts = {(row["head"], row["relation"], row["tail"]) for row in edges}
        if len(facts) != len(edges) or any(h not in keys or t not in keys or r not in permitted for h, r, t in facts):
            raise DataError("CSV có cạnh lặp, sai quan hệ hoặc đầu mút không tồn tại.")
        release, _ = self.graphs(payload.seed, "L3", "none")
        matches = keys == canonical.keys() and facts == set(map(tuple, release["triples"]))
        return {"nodes": len(nodes), "triples": len(edges), "schemas": {"nodes.csv": NODE_COLUMNS, "triples.csv": EDGE_COLUMNS},
                "matches_seed": matches, "version": self.index(payload.seed)["input_sha256"] if matches else None}

    def rankings(self, seed, level, exposure, k, method):
        if method not in V3_METHODS:
            raise DataError("Phương pháp chưa được hỗ trợ.")
        version, _ = self.selected_version(seed, level, exposure, k)
        metrics, predictions = self.cell(seed, level, exposure, k, version)
        rows = []
        for entry in predictions:
            methods = {**entry["methods"], "khop_path": entry["khop"][str(k)]}
            guesses = Counter(result["prediction"] for key, result in methods.items()
                              if result["prediction"] and key not in {"random_global", "random_2hop"})
            selected = methods[method]
            rows.append({"target": entry["target"], "anonymity_size": entry["anonymity_size"],
                         "agreement": guesses[selected["prediction"]], "prediction": selected["prediction"],
                         "score_margin": selected["score_margin"], "ranking": selected["ranking"]})
        rows.sort(key=lambda row: (not row["prediction"], -(row["score_margin"] or 0.0), -row["agreement"], row["target"]))
        return metrics, rows

    def explore(self, seed, level, exposure, k, target, candidate, method):
        if method not in V3_METHODS:
            raise DataError("Phương pháp chưa được hỗ trợ.")
        version, labels = self.selected_version(seed, level, exposure, k)
        release, public = self.graphs(seed, level, exposure, version)
        policy = self.policy(seed)
        sensitive_relations = {relation for relation, label in (labels or policy["relation_labels"]).items() if label == "sensitive"}
        graph = AssessmentGraph(release, public, policy["hub_fraction"], sensitive_relations)
        if target is None:
            target = graph.subjects[0]
        if target not in graph.subjects or candidate is not None and candidate not in graph.candidate_set:
            raise DataError("Mã hồ sơ hoặc ứng viên không có trong ô đang chọn.", 404)
        _, saved = self.cell(seed, level, exposure, k, version)
        row = next(row for row in saved if row["target"] == target)
        methods = {**row["methods"], "khop_path": row["khop"][str(k)]}
        selected = methods[method]
        candidate = candidate or selected["prediction"] or (selected["ranking"][0]["candidate"] if selected["ranking"] else None)
        paths = graph.examples(target, {candidate}, k, 4) if candidate else []
        triples = set(edge for path in paths for h, t in zip(path, path[1:]) for edge in graph.evidence[h, t])
        for neighbor in graph.ordered_neighbors[target][:18]:
            triples.update(graph.evidence[target, neighbor])
        shown = {target, *(node for h, _, t in triples for node in (h, t))}
        if candidate:
            shown.add(candidate)
        sensitive = graph.sensitive[target]
        sensitive_nodes = set().union(*sensitive.values())
        nodes = [{**graph.nodes[node], "role": "masked" if node == target else "candidate" if node in graph.candidate_set
                  else "sensitive" if node in sensitive_nodes else "anchor", "degree": graph.degree[node],
                  "hub": node in graph.hubs} for node in sorted(shown)]
        release_edges = set(map(tuple, release["triples"]))
        public_edges = set(map(tuple, public["triples"]))
        sides = {fact: "shared" if fact in release_edges and fact in public_edges
                 else "release" if fact in release_edges else "public" for fact in triples}
        edges = [{"id": edge_id(triple), "source": triple[0], "target": triple[2], "relation": triple[1],
                  "label": relation_label(triple[1]), "role": "context", "side": sides[triple]} for triple in sorted(triples)]
        qi = graph.qi_scores(target)
        matched = []
        conflicts = []
        if candidate:
            conflicts = graph.conflicts(target, candidate)
            right_anchors = set().union(*graph.attributes[candidate].values())
            matched = sorted({(left, right) for values in graph.attributes[target].values() for left in values
                              for right in right_anchors if graph.compatible(left, right)})
        return {"target": target, "candidate": candidate, "label": graph.nodes[candidate]["label"] if candidate else None,
                "graph": {"nodes": nodes, "edges": edges}, "methods": methods, "anonymity_size": len(qi),
                "anonymous_candidates": sorted(qi)[:50], "conflicts": conflicts, "matched": matched,
                "paths": [{"nodes": path, "hubs": [node for node in path[1:-1] if node in graph.hubs]} for path in paths],
                "sensitive": [{"relation": key, "value": graph.nodes[node]["label"]}
                              for key, values in sorted(sensitive.items()) for node in sorted(values)],
                "llm": {"status": "pending", "message": "Có thể yêu cầu evaluator giải thích bằng chứng."}}


def create_v3_router(service, ensure_local) -> APIRouter:
    workspace = Workspace(service)
    router = APIRouter(prefix="/api/v3")

    def change(payload, actor, action, update):
        try:
            return workspace.project.change(payload.revision, actor, action, update)
        except PostgresStorageError:
            raise DataError("Kho quy trình PostgreSQL chưa sẵn sàng. Hãy chạy migration.", 503) from None

    @router.get("/project")
    def project(request: Request):
        role(request, "auditor", "steward")
        try:
            state = workspace.project.read()
        except PostgresStorageError:
            raise DataError("Kho quy trình PostgreSQL chưa sẵn sàng. Hãy chạy migration.", 503) from None
        seed = (state["configuration"] or {}).get("seed", 4242)
        available = [value for value in SEEDS if (workspace.folder(value) / "index.json").is_file()]
        definition = workspace.policy(seed) if seed in available else None
        return {"state": state, "seeds": available, "definition": definition, "methods": V3_METHODS,
                "levels": RELEASE_LEVELS, "exposures": EXPOSURE_LEVELS, "calibration": "pending",
                "business_queries": [{"id": query["id"], "label": QUERY_LABELS[query["id"]]}
                                     for query in business_queries()]}

    @router.post("/configure")
    def configure(payload: Configure, request: Request):
        actor = role(request, "steward")
        ensure_local(request)
        index = workspace.index(payload.seed)
        if not payload.purpose.strip() or not payload.recipient.strip():
            raise DataError("Cần điền mục đích và bên nhận.")
        if payload.csv_version is not None and payload.csv_version != index["input_sha256"]:
            raise DataError("Phiên bản CSV chưa khớp seed đang chọn.", 409)
        allowed = [query["id"] for query in business_queries()]
        selected = allowed if payload.purpose_queries is None else payload.purpose_queries
        if len(set(selected)) != len(selected) or not set(selected) <= set(allowed):
            raise DataError("Truy vấn nghiệp vụ ngoài kế hoạch hoặc bị lặp.")

        def update(state):
            state.update(configuration={"seed": payload.seed, "purpose": payload.purpose.strip(),
                                        "recipient": payload.recipient.strip(), "input_sha256": index["input_sha256"],
                                        "purpose_queries": selected,
                                        "source": "csv" if payload.csv_version else "seed"},
                         policy=None, graph=None, audit=None, proposal=None, approval=None, reaudit=None, publication=None,
                         llm_jobs={})
            return state

        return change(payload, actor, "configured", update)

    @router.post("/preview")
    def preview(payload: Preview, request: Request):
        role(request, "steward")
        ensure_local(request)
        return workspace.preview(payload)

    @router.post("/policy")
    def approve_policy(payload: Policy, request: Request):
        actor = role(request, "steward")
        ensure_local(request)
        if (payload.labels.keys() != REGULAR_RELATIONS | SENSITIVE_RELATIONS
                or not all(label in {"regular", "sensitive"} for label in payload.labels.values())
                or any(payload.labels[field] != "sensitive" for field in SENSITIVE_RELATIONS)):
            raise DataError("Bảng nhãn không khớp danh mục hoặc bỏ che quan hệ HR bắt buộc.")

        def update(state):
            if not state["configuration"]:
                raise DataError("Cần cấu hình dữ liệu trước khi duyệt chính sách.", 409)
            definition = workspace.policy(state["configuration"]["seed"])
            state.update(policy={"version": f'{definition["version"]}.{state["revision"] + 1}',
                                 "status": "approved", "labels": payload.labels}, graph=None, audit=None,
                         proposal=None, approval=None, reaudit=None, publication=None)
            return state

        return change(payload, actor, "policy_approved", update)

    @router.post("/build")
    def build(payload: Scope, request: Request):
        actor = role(request, "steward")
        ensure_local(request)

        def update(state):
            if not state["policy"]:
                raise DataError("Chính sách cần Data Steward duyệt trước khi dựng KG.", 409)
            state.update(graph=workspace.ready_graph(state["configuration"]["seed"], payload, state["policy"]["labels"]),
                         audit=None, proposal=None, approval=None, reaudit=None, publication=None)
            return state

        return change(payload, actor, "graph_requested", update)

    @router.post("/audit")
    def audit(payload: Change, request: Request):
        actor = role(request, "auditor", "steward")
        ensure_local(request)

        def update(state):
            graph = state["graph"]
            if not graph or graph["status"] != "ready":
                raise DataError("Cần dựng KG đã duyệt trước khi kiểm toán.", 409)
            metrics, _ = workspace.cell(state["configuration"]["seed"], graph["level"], graph["exposure"], graph["k"], graph.get("version"))
            state["audit"] = {"metrics": metrics, "status": "completed"}
            return state

        return change(payload, actor, "audit_completed", update)

    @router.get("/assessment")
    def assessment(request: Request, seed: int = 4242, level: str = "L3", exposure: str = "mid", k: int = 2,
                   method: str = "resource_allocation", limit: int = Query(20, ge=1, le=100)):
        role(request, "auditor", "steward")
        metrics, rows = workspace.rankings(seed, level, exposure, k, method)
        report = _read(workspace.reports / f"grid_L_{seed}.json")
        trend = {name: [{"level": cell["level"], "rho": cell["methods"][method]["rho"],
                         "utility": cell["utility"]["retained_ordinary_fraction"]}
                        for cell in report["cells"] if cell["exposure"] == name and cell["k"] == k
                        and cell["level"] in RELEASE_LEVELS[:4]]
                 for name in EXPOSURE_LEVELS}
        return {"metrics": metrics, "rows": rows[:limit], "trend": trend, "calibration": "pending"}

    @router.get("/explorer")
    def explorer(request: Request, seed: int = 4242, level: str = "L3", exposure: str = "mid", k: int = 2,
                 target: str | None = None, candidate: str | None = None, method: str = "resource_allocation"):
        role(request, "auditor", "steward")
        return workspace.explore(seed, level, exposure, k, target, candidate, method)

    @router.get("/risk-sources")
    def risk_sources(request: Request, seed: int = 4242, level: str = "L3", exposure: str = "mid"):
        role(request, "auditor", "steward")
        return workspace.sources(workspace.project.read(), seed, level, exposure)

    @router.get("/audit-log")
    def audit_log(request: Request):
        role(request, "auditor", "steward")
        return {"events": workspace.project.log()}

    def enqueue(payload, actor, kind, scope, model_input):
        def update(state):
            jobs = state.setdefault("llm_jobs", {})
            if jobs.get(kind, {}).get("status") == "queued":
                raise DataError("Yêu cầu cùng loại đang chờ evaluator xử lý.", 409)
            jobs[kind] = {"id": state["revision"] + 1, "status": "queued", "scope": scope, "input": model_input}
            return state

        return change(payload, actor, "llm_requested", update)

    @router.post("/llm/classify")
    def suggest_label(payload: ClassificationRequest, request: Request):
        actor = role(request, "steward")
        ensure_local(request)
        if payload.relation not in REGULAR_RELATIONS | SENSITIVE_RELATIONS:
            raise DataError("Quan hệ ngoài danh mục công ty giả lập v3.")
        release, _ = workspace.graphs(payload.seed, "L3", "none")
        samples = sorted({tail for _, relation, tail in release["triples"] if relation == payload.relation})[:4]
        scope = {"seed": payload.seed, "relation": payload.relation}
        return enqueue(payload, actor, "classification", scope,
                       {"relation": payload.relation, "description": relation_label(payload.relation), "samples": samples})

    @router.post("/llm/explain")
    def request_explanation(payload: ExplanationRequest, request: Request):
        actor = role(request, "auditor", "steward")
        ensure_local(request)
        fields = payload.model_dump(exclude={"revision"})
        evidence = workspace.explore(**fields)
        if payload.target == payload.candidate:
            raise DataError("Chọn ứng viên khác mã che.")
        facts = [(edge["source"], edge["relation"], edge["target"]) for edge in evidence["graph"]["edges"]][:60]
        scores = {method: next((row["score"] for row in result["ranking"] if row["candidate"] == payload.candidate), None)
                  for method, result in evidence["methods"].items()}
        return enqueue(payload, actor, "explanation", fields,
                       {"target": payload.target, "candidate": payload.candidate, "facts": facts, "scores": scores})

    @router.post("/propose")
    def request_proposal(payload: ProposalRequest, request: Request):
        actor = role(request, "auditor", "steward")
        ensure_local(request)
        ranked = payload.strategy in {"ranked", "greedy"}
        if payload.strategy not in STRATEGIES and not ranked:
            raise DataError("Biện pháp giảm thiểu không hợp lệ.")
        if (payload.strategy == "ranked") != (payload.choice is not None):
            raise DataError("Cần chọn đúng mã đề xuất đang xếp hạng.")

        def update(state):
            if not state["audit"]:
                raise DataError("Cần kiểm toán phiên bản trước khi đề xuất.", 409)
            if payload.strategy == "relabel" and state["graph"]["level"] not in RELEASE_LEVELS[4:]:
                raise DataError("Sửa nhãn chỉ áp dụng cho corpus mô phỏng lỗi gán nhãn.", 409)
            proposal = {"status": "pending_evaluator", "strategy": payload.strategy}
            if ranked:
                scope = state["graph"]
                analysis = workspace.sources(state, state["configuration"]["seed"], scope["level"], scope["exposure"])
                choices = {row["id"] for row in analysis.get("proposals", [])}
                if not analysis.get("eligible") or not choices or (payload.choice and payload.choice not in choices):
                    raise DataError("Cần kết quả R8 khớp đúng bản phát hành đã kiểm toán ở k = 2.", 409)
                proposal.update(choice=payload.choice, analysis_sha256=analysis["analysis_sha256"])
            state.update(proposal=proposal,
                         approval=None, reaudit=None, publication=None)
            return state

        return change(payload, actor, "mitigation_requested", update)

    @router.post("/approve-mitigation")
    def approve_mitigation(payload: Change, request: Request):
        actor = role(request, "steward")
        ensure_local(request)

        def update(state):
            proposal = state["proposal"] or {}
            if proposal.get("status") != "proposed" or not proposal.get("count"):
                raise DataError("Cần đề xuất có thay đổi trước khi phê duyệt.", 409)
            state.update(approval={"status": "approved", "proposal_id": proposal["proposal_id"], "actor": actor,
                                   "occurred_at": datetime.now(timezone.utc).isoformat(timespec="seconds")},
                         reaudit=None, publication=None)
            return state

        return change(payload, actor, "mitigation_approved", update)

    @router.post("/reaudit")
    def request_reaudit(payload: Change, request: Request):
        actor = role(request, "auditor", "steward")
        ensure_local(request)

        def update(state):
            if not state["approval"] or state.get("publication"):
                raise DataError("Cần phê duyệt đề xuất cho phiên bản chưa phát hành.", 409)
            state["reaudit"] = {"status": "pending_evaluator"}
            return state

        return change(payload, actor, "reaudit_requested", update)

    @router.get("/report/{format}")
    def report(format: str, request: Request):
        role(request, "auditor", "steward")
        if format not in {"html", "pdf"}:
            raise DataError("Định dạng báo cáo chưa được hỗ trợ.", 404)
        review = workspace.project.read().get("reaudit") or {}
        if review.get("status") != "completed":
            raise DataError("Cần kiểm toán lại để xuất báo cáo.", 409)
        path = workspace.version(review["version"]) / f"report.{format}"
        if not path.is_file():
            raise DataError("Bản báo cáo còn đang chờ tạo.", 409)
        return FileResponse(path, filename=f"minh-hoa-privacy-risk.{format}",
                            headers={"Cache-Control": "no-store"})

    @router.post("/publish")
    def publish(payload: Change, request: Request):
        actor = role(request, "steward")
        ensure_local(request)

        def update(state):
            result = state.get("reaudit") or {}
            if not state["approval"] or result.get("status") != "completed" or not result["gate"]["passed"]:
                raise DataError("Phiên bản chưa đáp ứng phê duyệt và các điều kiện phát hành.", 409)
            workspace.release_file(result["version"], result.get("release_sha256"))
            state["publication"] = {"version": result["version"], "release_sha256": result["release_sha256"], "actor": actor,
                                    "occurred_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
            return state

        return change(payload, actor, "release_published", update)

    @router.get("/release")
    def issued_release(request: Request):
        role(request, "partner", "steward", "auditor")
        publication = workspace.project.read()["publication"]
        if not publication:
            raise DataError("Chưa có phiên bản được phát hành.", 404)
        path = workspace.release_file(publication["version"], publication.get("release_sha256"))
        return FileResponse(path, media_type="application/json", filename="minh-hoa-release.json")

    return router

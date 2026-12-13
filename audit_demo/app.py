"""FastAPI routes for published graph data and the built local UI."""
from __future__ import annotations

from pathlib import Path
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from urllib.parse import urlsplit
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.gzip import GZipMiddleware
from starlette.concurrency import run_in_threadpool

from .service import AuditService, DataError, ROOT
from .reveal import IdentityReveal


class RevealRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    dataset: str = Field(max_length=80)
    corpus: str = Field(max_length=40)
    target: str = Field(min_length=1, max_length=160)
    method: str = Field(max_length=80)
    candidate: str | None = Field(default=None, max_length=160)


class SourceTriplePageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    graph_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    relation: str = Field(min_length=1, max_length=80)
    subject_type: str = Field(min_length=1, max_length=60)
    target_type: str = Field(min_length=1, max_length=60)
    offset: int = Field(default=0, ge=0)
    limit: int = Field(default=10, ge=1, le=100)


def create_app(service: AuditService | None = None, web_dir: Path | str | None = None) -> FastAPI:
    if service is None:
        from audit_storage.settings import Settings
        settings = Settings.from_env()
        if settings.backend == "database":
            from audit_storage.runtime import create_database_service
            service = create_database_service(settings)
        else:
            service = AuditService()

    @asynccontextmanager
    async def lifespan(app):
        yield
        if hasattr(service, "close"):
            service.close()

    app = FastAPI(title="Audit & Explorer", version="1.1.0", docs_url="/api/docs", redoc_url=None,
                  lifespan=lifespan)
    app.state.service = service
    app.state.offline_auditoring = False
    app.add_middleware(GZipMiddleware, minimum_size=2048, compresslevel=5)
    identities = IdentityReveal(service.root)
    build = Path(web_dir) if web_dir is not None else ROOT / "web/dist"

    async def log_error(request, status_code):
        actions = {"/api/audit": "audit_view", "/api/explorer": "explorer_view",
                   "/api/audit/export.csv": "csv_export", "/api/datasets": "datasets_view",
                   "/api/cases": "cases_view", "/api/explorer/reveal": "identity_reveal"}
        action = actions.get(request.url.path)
        if action and hasattr(app.state.service, "record_event"):
            try:
                # Do not copy URLs, search terms, target IDs or request bodies.
                await run_in_threadpool(app.state.service.record_event, action,
                                        outcome="error", counts={"status_code": status_code})
            except DataError:
                return JSONResponse({"detail": "Kho audit log chưa sẵn sàng."}, status_code=503)
        return None

    @app.exception_handler(DataError)
    async def data_error_handler(request, error):
        unavailable = await log_error(request, error.status_code)
        if unavailable is not None:
            return unavailable
        return JSONResponse({"detail": str(error)}, status_code=error.status_code)

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(request, error):
        unavailable = await log_error(request, 422)
        if unavailable is not None:
            return unavailable
        return await request_validation_exception_handler(request, error)

    @app.get("/api/health")
    def health():
        if hasattr(app.state.service, "storage_health"):
            result = app.state.service.storage_health()
            return JSONResponse(result, status_code=200 if result["status"] == "ok" else 503)
        return {"status": "ok", "mode": "published_cache_only"}

    def log(action, context=None, counts=None):
        if hasattr(app.state.service, "record_event"):
            app.state.service.record_event(action, context=context, counts=counts)

    @app.get("/api/datasets")
    def datasets():
        result = app.state.service.datasets()
        log("datasets_view", counts={"datasets": len(result["datasets"])})
        return result

    def ensure_local_presentation(request: Request):
        host = request.client.host if request.client else ""
        if host not in {"127.0.0.1", "::1", "testclient"} or request.url.hostname not in {"127.0.0.1", "localhost", "::1", "testserver"}:
            raise DataError("Chức năng đối chiếu chỉ dùng trên máy trình diễn.", 403)
        origin = request.headers.get("origin")
        if origin and urlsplit(origin).netloc != request.headers.get("host"):
            raise DataError("Yêu cầu đối chiếu phải đến từ chính website.", 403)
        if request.headers.get("sec-fetch-site") == "cross-site":
            raise DataError("Yêu cầu đối chiếu phải đến từ chính website.", 403)

    def is_direct_offline_request(request: Request) -> bool:
        return app.state.offline_auditoring and not any(
            header in request.headers for header in ("forwarded", "x-forwarded-for", "x-forwarded-host", "x-real-ip")
        )

    def ensure_offline_auditoring(request: Request):
        ensure_local_presentation(request)
        if not is_direct_offline_request(request):
            raise DataError("Kiểm toán offline chỉ mở trực tiếp trên máy cục bộ.", 403)

    @app.post("/api/source-triples/build")
    def build_source_graph(request: Request):
        ensure_local_presentation(request)
        from .source_triples import build_source_triple_summary

        try:
            result = build_source_triple_summary()
        except (OSError, ValueError, KeyError) as error:
            raise DataError("Không dựng được triple từ bộ dữ liệu nguồn.", 503) from error
        return JSONResponse(result, headers={"Cache-Control": "no-store"})

    def ensure_internal_audit(request: Request):
        ensure_local_presentation(request)
        from .v3 import role

        if not request.headers.get("x-mach-role"):
            raise DataError("Cần vai trò kiểm toán nội bộ để thực hiện thao tác này.", 403)
        role(request, "auditor", "steward")

    @app.post("/api/internal/source-triples/page")
    def inspect_source_graph(payload: SourceTriplePageRequest, request: Request):
        ensure_internal_audit(request)
        from .source_triples import source_triple_page

        try:
            result = source_triple_page(**payload.model_dump(), include_employee_names=is_direct_offline_request(request))
        except DataError:
            raise
        except (OSError, ValueError, KeyError) as error:
            raise DataError("Không đọc được chi tiết bản dựng nguồn.", 503) from error
        return JSONResponse(result, headers={"Cache-Control": "no-store"})

    @app.post("/api/internal/{mode}-masking/build")
    def build_masked_graph(mode: Literal["two-key", "full"], request: Request):
        ensure_internal_audit(request)
        from .masking import build_masking_summary

        try:
            result = build_masking_summary(mode)
        except (OSError, ValueError, KeyError) as error:
            raise DataError("Không mask được bộ dữ liệu.", 503) from error
        return JSONResponse(result, headers={"Cache-Control": "no-store"})

    @app.post("/api/internal/{mode}-masking/page")
    def inspect_masked_graph(mode: Literal["two-key", "full"], payload: SourceTriplePageRequest, request: Request):
        ensure_internal_audit(request)
        from .masking import masking_page

        try:
            result = masking_page(mode, **payload.model_dump())
        except DataError:
            raise
        except (OSError, ValueError, KeyError) as error:
            raise DataError("Không đọc được chi tiết bản masking.", 503) from error
        return JSONResponse(result, headers={"Cache-Control": "no-store"})

    def filters(dataset, corpus, method, subject_type, q, decision, min_degree, sensitive, sort, correctness, request):
        if correctness not in {"all", "correct", "incorrect"}:
            raise DataError("Bộ lọc kết quả dự đoán không hợp lệ.")
        if not subject_type:
            subject_type = app.state.service._spec(dataset, corpus)[0]["types"][0]
        result = dict(dataset=dataset, corpus=corpus, method=method, subject_type=subject_type, q=q,
                    decision_filter=decision, min_degree=min_degree, sensitive=sensitive, sort=sort)
        if correctness != "all":
            ensure_local_presentation(request)
            app.state.service._validate_method(method)
            graph = app.state.service.load(dataset, corpus)
            result["allowed_targets"] = identities.matching_targets(graph, method, correctness)
        return result

    @app.get("/api/audit/export.csv")
    def export_csv(request: Request, dataset: str = "fb15k_237", corpus: str = "15", method: str = "resource_allocation",
                   subject_type: str = "", q: str = "", decision: str = "all", min_degree: int = Query(0, ge=0),
                   sensitive: str = "", sort: str = "margin_desc", correctness: str = "all"):
        content = app.state.service.export_csv(**filters(dataset, corpus, method, subject_type, q, decision,
                                                       min_degree, sensitive, sort, correctness, request))
        log("csv_export", {"dataset": dataset, "corpus": corpus}, {"bytes": len(content.encode("utf-8"))})
        return Response(content, media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": 'attachment; filename="audit-results.csv"', "Cache-Control": "no-store"})

    @app.get("/api/audit")
    def audit(request: Request, dataset: str = "fb15k_237", corpus: str = "15", method: str = "resource_allocation",
              subject_type: str = "", q: str = "", decision: str = "all", min_degree: int = Query(0, ge=0),
              sensitive: str = "", sort: str = "margin_desc", page: int = Query(1, ge=1),
              page_size: int = Query(20, ge=1, le=100), correctness: str = "all"):
        result = app.state.service.audit(**filters(dataset, corpus, method, subject_type, q, decision,
                                                  min_degree, sensitive, sort, correctness, request), page=page, page_size=page_size)
        log("audit_view", result["context"], {"subjects": result["metrics"]["subjects"], "returned": len(result["rows"])})
        return JSONResponse(result, headers={"Cache-Control": "no-store"}) if correctness != "all" else result

    @app.get("/api/explorer")
    def explorer(target: str, dataset: str = "fb15k_237", corpus: str = "15",
                 method: str = "resource_allocation", candidate: str | None = None):
        result = app.state.service.explorer(dataset, corpus, target, method, candidate)
        log("explorer_view", result["context"], {"nodes": result["graph_counts"]["shown_nodes"],
                                               "edges": result["graph_counts"]["shown_edges"]})
        return result

    @app.get("/api/cases")
    def cases(dataset: str | None = None, corpus: str | None = None):
        result = app.state.service.cases(dataset, corpus)
        log("cases_view", counts={"items": len(result["cases"])})
        return result

    @app.post("/api/explorer/reveal")
    def reveal_identity(payload: RevealRequest, request: Request):
        # This is an explicit local presentation action, never a graph input.
        ensure_local_presentation(request)
        result = app.state.service.explorer(**payload.model_dump())
        revealed = identities.reveal(result)
        log("identity_reveal", result["context"], {"subjects": 1, "nodes": len(revealed["labels"])})
        return JSONResponse(revealed, headers={"Cache-Control": "no-store", "Pragma": "no-cache"})

    from .v3 import create_v3_router
    from .paper_flow import create_paper_flow_router
    from .two_key import create_two_key_router
    from .deal import create_deal_router
    from .full_mask_auditoring import create_full_mask_router
    app.include_router(create_v3_router(service, ensure_local_presentation))
    app.include_router(create_full_mask_router(service, ensure_offline_auditoring))
    app.include_router(create_two_key_router(service, ensure_local_presentation, ensure_offline_auditoring))
    app.include_router(create_deal_router(service, ensure_local_presentation))
    app.include_router(create_paper_flow_router(service.root))
    from .gateway import create_gateway_router
    app.include_router(create_gateway_router(service.root))

    @app.get("/api/{unknown:path}")
    def unknown_api(unknown: str):
        return JSONResponse({"detail": "API không tồn tại."}, status_code=404)

    if (build / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=build / "assets"), name="assets")

    @app.get("/")
    @app.get("/login")
    @app.get("/user")
    @app.get("/admin")
    @app.get("/admin/run")
    @app.get("/admin/accounts")
    @app.get("/admin/log")
    @app.get("/admin/public-kg")
    @app.get("/admin/policy")
    @app.get("/admin/policy-request")
    @app.get("/paper")
    @app.get("/audit")
    @app.get("/explorer")
    @app.get("/company")
    @app.get("/deal")
    def index(request: Request):
        page = build / "index.html"
        if page.is_file():
            view = request.query_params.get("view")
            if (app.state.offline_auditoring and request.url.path == "/company"
                    and view in {"auditoring", "auditoring-full"}):
                ensure_offline_auditoring(request)
                from .full_mask_auditoring import offline_full_mask_html
                from .offline_auditoring import offline_auditoring_html

                html = (offline_auditoring_html(page, service.root) if view == "auditoring"
                        else offline_full_mask_html(page, service.root))
                return HTMLResponse(html, headers={
                    "Cache-Control": "private, no-store",
                    "Cross-Origin-Resource-Policy": "same-origin",
                    "X-Frame-Options": "DENY",
                })
            return FileResponse(page)
        return HTMLResponse("<!doctype html><html lang='vi'><meta charset='utf-8'>"
                            "<title>Audit &amp; Explorer</title><body style='font-family:system-ui;padding:48px'>"
                            "<h1>API Audit &amp; Explorer đang chạy</h1>"
                            "<p>Chưa có bản build giao diện. Chạy <code>npm install</code> và "
                            "<code>npm run build</code> trong thư mục <code>web</code>, rồi tải lại trang.</p>"
                            "<p><a href='/api/docs'>Mở tài liệu API</a></p></body></html>")

    return app


app = create_app()

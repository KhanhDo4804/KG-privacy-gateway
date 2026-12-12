"""M&A due-diligence routes (flow 2). Read-only views of published projections; no answer keys."""
from pathlib import Path

from fastapi import APIRouter, Query, Request

from .deal_public import DealViews
from .v3 import role


READERS = ("steward", "auditor", "evaluator")


def create_deal_router(service, ensure_local):
    router = APIRouter(prefix="/api/deal")
    views = DealViews(Path(service.root))

    def access(request):
        ensure_local(request)
        return role(request, *READERS)

    @router.get("/seeds")
    def seeds(request: Request):
        access(request)
        return {"seeds": views.seeds()}

    @router.get("/summary")
    def summary(request: Request, seed: int = Query(4242)):
        access(request)
        return views.summary(seed)

    @router.get("/graph")
    def graph(request: Request, seed: int = Query(4242), exposure: str = Query("mid", max_length=10),
              stage: str = Query("before", max_length=10), target: str | None = Query(None, max_length=20)):
        """Neighbourhood of one masked key: its released fields and the public profiles that share them."""
        access(request)
        return views.graph(seed, exposure, stage, target)

    return router

"""claims-api: a tiny stand-in for a claim-submission service.

It exposes the two metrics the SLOs are built on and a /admin/chaos endpoint
to inject server errors or slow responses, so the alerts can be watched
firing and clearing. Synthetic data only.
"""

from __future__ import annotations

import asyncio
import random
import time
import uuid
from collections import OrderedDict

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, Response
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Histogram,
    generate_latest,
)
from pydantic import BaseModel, Field

# The latency SLO threshold (2.0 s) must be one of these bucket boundaries,
# or the SLI can't be computed exactly. tests/test_claims_api.py checks it.
BUCKETS = (0.05, 0.1, 0.25, 0.5, 1.0, 2.0, 5.0, 10.0)

REGISTRY = CollectorRegistry()
REQUESTS = Counter(
    "http_requests",
    "HTTP requests by route, method and status code",
    ["route", "method", "code"],
    registry=REGISTRY,
)
LATENCY = Histogram(
    "http_request_duration_seconds",
    "HTTP request duration in seconds",
    ["route", "method", "code"],
    buckets=BUCKETS,
    registry=REGISTRY,
)

MAX_CLAIMS = 10_000


class Chaos(BaseModel):
    error_rate: float = Field(
        0.0, ge=0, le=1, description="Share of claim submissions that return 503"
    )
    latency_ms: int = Field(
        0, ge=0, le=10_000, description="Extra delay added to slow requests"
    )
    latency_ratio: float = Field(
        0.0, ge=0, le=1, description="Share of claim submissions that are slowed"
    )


class ClaimIn(BaseModel):
    member_id: str = Field(min_length=3, max_length=32)
    provider_id: str = Field(min_length=3, max_length=32)
    amount: float = Field(gt=0, le=100_000)


def create_app() -> FastAPI:
    app = FastAPI(title="claims-api")
    app.state.chaos = Chaos()
    app.state.claims = OrderedDict()

    @app.middleware("http")
    async def record_metrics(request: Request, call_next):
        start = time.perf_counter()
        code = 500
        try:
            response = await call_next(request)
            code = response.status_code
            return response
        finally:
            route = request.scope.get("route")
            # Label by route template ("/claims/{claim_id}"), never the raw
            # path, so one label value per endpoint instead of one per claim.
            path = getattr(route, "path", "unmatched")
            if path != "/metrics":
                labels = (path, request.method, str(code))
                REQUESTS.labels(*labels).inc()
                LATENCY.labels(*labels).observe(time.perf_counter() - start)

    @app.post("/claims", status_code=201)
    async def submit_claim(claim: ClaimIn):
        chaos: Chaos = app.state.chaos
        if chaos.latency_ratio and random.random() < chaos.latency_ratio:
            await asyncio.sleep(chaos.latency_ms / 1000)
        if chaos.error_rate and random.random() < chaos.error_rate:
            return JSONResponse({"detail": "claims store unavailable"}, status_code=503)
        claim_id = str(uuid.uuid4())
        store: OrderedDict = app.state.claims
        store[claim_id] = claim.model_dump()
        while len(store) > MAX_CLAIMS:
            store.popitem(last=False)
        return {"claim_id": claim_id, "status": "received"}

    @app.get("/claims/{claim_id}")
    async def get_claim(claim_id: str):
        claim = app.state.claims.get(claim_id)
        if claim is None:
            raise HTTPException(status_code=404, detail="claim not found")
        return {"claim_id": claim_id, **claim}

    @app.get("/admin/chaos")
    async def get_chaos() -> Chaos:
        return app.state.chaos

    @app.post("/admin/chaos")
    async def set_chaos(chaos: Chaos) -> Chaos:
        app.state.chaos = chaos
        return chaos

    @app.get("/healthz")
    async def healthz():
        return {"status": "ok"}

    @app.get("/metrics")
    async def metrics():
        return Response(generate_latest(REGISTRY), media_type=CONTENT_TYPE_LATEST)

    return app


app = create_app()

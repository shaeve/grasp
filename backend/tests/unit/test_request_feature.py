"""RequestIdMiddleware binds request id + feature (route path) for metrics."""
from __future__ import annotations

from fastapi import FastAPI
from fastapi.testclient import TestClient

import monitoring.metrics as metrics
from monitoring.logging import RequestIdMiddleware


def _app(holder: dict) -> FastAPI:
    app = FastAPI()
    app.add_middleware(RequestIdMiddleware)

    @app.get("/probe")
    def probe():
        # Read the metrics contextvars as seen inside the request.
        holder["feature"] = metrics._feature_var.get()
        holder["request_id"] = metrics._request_id_var.get()
        return {"ok": True}

    return app


def test_feature_bound_during_request_and_cleared_after():
    metrics.clear_request()
    holder: dict = {}
    client = TestClient(_app(holder))
    resp = client.get("/probe")
    assert resp.status_code == 200
    assert holder["feature"] == "/probe"
    assert holder["request_id"]  # non-empty
    # X-Request-ID still echoed (existing behavior preserved).
    assert resp.headers.get("X-Request-ID")
    # Outside any request the feature is back to the default.
    assert metrics._feature_var.get() == "-"

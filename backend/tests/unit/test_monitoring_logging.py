"""Unit tests for structlog config and the request-id middleware."""

import asyncio

import structlog
from starlette.requests import Request
from starlette.responses import PlainTextResponse, Response

from monitoring.logging import RequestIdMiddleware, configure_logging, get_logger


async def _dummy_app(scope, receive, send):  # pragma: no cover - never invoked
    return None


def _make_request(headers: dict[str, str]) -> Request:
    raw = [(k.lower().encode(), v.encode()) for k, v in headers.items()]
    return Request({"type": "http", "method": "GET", "path": "/", "headers": raw})


def test_configure_logging_idempotent_and_logger_usable():
    configure_logging()
    configure_logging()  # second call is a no-op, must not raise
    logger = get_logger("test")
    assert hasattr(logger, "info")


def test_request_id_generated_bound_and_echoed():
    mw = RequestIdMiddleware(_dummy_app)
    captured: dict[str, object] = {}

    async def call_next(request: Request) -> Response:
        captured["ctx"] = structlog.contextvars.get_contextvars()
        return PlainTextResponse("ok")

    resp = asyncio.run(mw.dispatch(_make_request({}), call_next))
    rid = resp.headers["X-Request-ID"]
    assert rid  # a non-empty id was generated
    # The same id was bound into the log context during the request.
    assert captured["ctx"].get("request_id") == rid
    # Context is cleared again after the request completes.
    assert "request_id" not in structlog.contextvars.get_contextvars()


def test_request_id_respected_from_inbound_header():
    mw = RequestIdMiddleware(_dummy_app)

    async def call_next(request: Request) -> Response:
        return PlainTextResponse("ok")

    resp = asyncio.run(mw.dispatch(_make_request({"X-Request-ID": "abc123"}), call_next))
    assert resp.headers["X-Request-ID"] == "abc123"

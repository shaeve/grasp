"""structlog configuration and a request-id middleware.

ARCHITECTURE.md §3 item 9: the old code had no request IDs and only print
statements. This wires `structlog` (console by default, JSON when LOG_JSON=true)
and a middleware that stamps every request with an id, binds it into the
log context, and echoes it back as the `X-Request-ID` response header — the
foundation Langfuse spans hook into later (Phase 11).
"""

from __future__ import annotations

import logging
import os
import uuid
from typing import Any

import structlog
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

_CONFIGURED = False


def configure_logging() -> None:
    """Configure structlog once (idempotent)."""
    global _CONFIGURED
    if _CONFIGURED:
        return
    logging.basicConfig(format="%(message)s", level=logging.INFO)
    renderer: Any = (
        structlog.processors.JSONRenderer()
        if os.getenv("LOG_JSON", "").lower() == "true"
        else structlog.dev.ConsoleRenderer()
    )
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso"),
            renderer,
        ],
        wrapper_class=structlog.make_filtering_bound_logger(logging.INFO),
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=True,
    )
    _CONFIGURED = True


def get_logger(name: str = "app") -> Any:
    """Return a bound structlog logger, configuring logging on first use."""
    configure_logging()
    return structlog.get_logger(name)


class RequestIdMiddleware(BaseHTTPMiddleware):
    """Bind a per-request id into the log context and echo it back."""

    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(request_id=request_id)
        try:
            response = await call_next(request)
        finally:
            structlog.contextvars.clear_contextvars()
        response.headers["X-Request-ID"] = request_id
        return response

"""Per-operation telemetry for the observability layer (#7).

One text-free event per LLM / retrieval call is recorded at the choke-points
via `observe(...)`. Recording is best-effort: a failure to record is swallowed
and logged, never raised into the request path. Token and cost figures are
estimates (the provider adapters return only text, so exact usage is not
available without changing their contract).
"""
from __future__ import annotations

import math
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
from time import perf_counter
from typing import Any, Iterator

from monitoring.logging import get_logger

# ---- injected store --------------------------------------------------------
_store: Any | None = None


def set_metrics_store(store: Any | None) -> None:
    """Point event recording at a store with `add_event(event: dict)` (or None)."""
    global _store
    _store = store


# ---- per-request context ---------------------------------------------------
_request_id_var: ContextVar[str] = ContextVar("obs_request_id", default="")
_feature_var: ContextVar[str] = ContextVar("obs_feature", default="-")


def bind_request(request_id: str, feature: str) -> None:
    _request_id_var.set(request_id)
    _feature_var.set(feature)


def clear_request() -> None:
    _request_id_var.set("")
    _feature_var.set("-")


# ---- estimators ------------------------------------------------------------
def estimate_tokens(text: str) -> int:
    """Rough token estimate: ~4 characters per token."""
    if not text:
        return 0
    return math.ceil(len(text) / 4)


def estimate_messages_tokens(messages: list[dict[str, Any]]) -> int:
    """Estimate prompt tokens across an OpenAI-style message list."""
    joined = "".join(str(m.get("content", "")) for m in messages)
    return estimate_tokens(joined)


# Per-model price as (input_per_1M, output_per_1M) in USD. Estimates only;
# unknown or free models fall back to (0, 0) so cost is 0. The default Groq
# model is free. The paid entries are illustrative examples.
PRICES: dict[str, tuple[float, float]] = {
    "openai/gpt-oss-120b": (0.0, 0.0),
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-4o": (2.50, 10.00),
}


def estimate_cost(model: str, prompt_tokens: int, completion_tokens: int) -> float:
    """Estimated USD cost from token counts and the PRICES table."""
    in_rate, out_rate = PRICES.get(model, (0.0, 0.0))
    return prompt_tokens / 1_000_000 * in_rate + completion_tokens / 1_000_000 * out_rate


def percentile(values: list[float], p: float) -> float:
    """Nearest-rank percentile; 0.0 for empty. p in [0, 100]."""
    if not values:
        return 0.0
    s = sorted(values)
    rank = max(1, min(len(s), math.ceil(p / 100 * len(s))))
    return float(s[rank - 1])


# ---- observe ---------------------------------------------------------------
class _Obs:
    """Mutable handle a caller fills in inside an `observe(...)` block."""

    __slots__ = ("prompt_tokens", "completion_tokens", "extra")

    def __init__(self) -> None:
        self.prompt_tokens: int = 0
        self.completion_tokens: int = 0
        self.extra: dict[str, Any] = {}


def _safe_record(event: dict[str, Any]) -> None:
    """Persist one event; never raise into the caller."""
    if _store is None:
        return
    try:
        _store.add_event(event)
    except Exception as exc:  # noqa: BLE001 - recording must never break a request
        try:
            get_logger("metrics").warning("metrics.record_failed", error=str(exc))
        except Exception:  # noqa: BLE001 - even logging must not raise here
            pass


@contextmanager
def observe(kind: str, *, provider: str = "", model: str = "") -> Iterator[_Obs]:
    """Record one event for the wrapped operation (best-effort).

    On exit records status 'ok', or 'error' with the exception class name when
    the body raised (then re-raises). Latency, cost, request id and feature are
    filled in automatically; the caller sets token counts and `extra`.
    """
    obs = _Obs()
    t0 = perf_counter()
    status, error = "ok", ""
    try:
        yield obs
    except GeneratorExit:
        # A consumer closed a streaming generator early (client disconnect).
        # That is not a failed call, so leave status "ok"; re-raise to honor
        # generator-close semantics.
        raise
    except BaseException as exc:  # noqa: BLE001 - classify then re-raise unchanged
        status, error = "error", type(exc).__name__
        raise
    finally:
        latency_ms = int((perf_counter() - t0) * 1000)
        _safe_record(
            {
                "ts": datetime.now(timezone.utc).isoformat(),
                "request_id": _request_id_var.get(),
                "kind": kind,
                "feature": _feature_var.get(),
                "provider": provider,
                "model": model,
                "latency_ms": latency_ms,
                "prompt_tokens": obs.prompt_tokens,
                "completion_tokens": obs.completion_tokens,
                "cost_usd": estimate_cost(model, obs.prompt_tokens, obs.completion_tokens),
                "status": status,
                "error": error,
                "extra": obs.extra,
            }
        )

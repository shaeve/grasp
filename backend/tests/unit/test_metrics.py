"""monitoring/metrics.py: estimators, prices, contextvars, observe()."""
from __future__ import annotations

from typing import Any

import pytest

import monitoring.metrics as metrics


class _FakeStore:
    def __init__(self, boom: bool = False) -> None:
        self.events: list[dict[str, Any]] = []
        self.boom = boom

    def add_event(self, event: dict[str, Any]) -> None:
        if self.boom:
            raise RuntimeError("store down")
        self.events.append(event)


@pytest.fixture(autouse=True)
def _reset():
    metrics.set_metrics_store(None)
    metrics.clear_request()
    yield
    metrics.set_metrics_store(None)
    metrics.clear_request()


def test_estimate_tokens():
    assert metrics.estimate_tokens("") == 0
    assert metrics.estimate_tokens("a" * 8) == 2


def test_estimate_messages_tokens():
    msgs = [{"role": "system", "content": "a" * 4}, {"role": "user", "content": "b" * 4}]
    assert metrics.estimate_messages_tokens(msgs) == 2


def test_estimate_cost_free_default_zero():
    assert metrics.estimate_cost("some-unknown-model", 100, 100) == 0.0
    assert metrics.estimate_cost("openai/gpt-oss-120b", 1000, 1000) == 0.0


def test_estimate_cost_paid():
    # gpt-4o-mini sample rate: (0.15, 0.60) per 1M tokens
    cost = metrics.estimate_cost("gpt-4o-mini", 1_000_000, 1_000_000)
    assert round(cost, 6) == 0.75


def test_percentile():
    assert metrics.percentile([10, 20, 30, 40, 100], 50) == 30.0
    assert metrics.percentile([10, 20, 30, 40, 100], 95) == 100.0
    assert metrics.percentile([], 50) == 0.0


def test_observe_records_ok():
    fake = _FakeStore()
    metrics.set_metrics_store(fake)
    with metrics.observe("llm", provider="groq", model="m") as o:
        o.prompt_tokens = 5
        o.completion_tokens = 7
    assert len(fake.events) == 1
    e = fake.events[0]
    assert e["status"] == "ok"
    assert e["kind"] == "llm"
    assert e["provider"] == "groq"
    assert e["model"] == "m"
    assert e["prompt_tokens"] == 5
    assert e["completion_tokens"] == 7
    assert e["latency_ms"] >= 0
    assert e["cost_usd"] == 0.0
    assert isinstance(e["ts"], str) and e["ts"].startswith("20")


def test_observe_records_error_and_reraises():
    fake = _FakeStore()
    metrics.set_metrics_store(fake)
    with pytest.raises(ValueError):
        with metrics.observe("llm") as o:
            o.prompt_tokens = 1
            raise ValueError("boom")
    assert len(fake.events) == 1
    assert fake.events[0]["status"] == "error"
    assert fake.events[0]["error"] == "ValueError"


def test_observe_uses_contextvars():
    fake = _FakeStore()
    metrics.set_metrics_store(fake)
    metrics.bind_request("rid", "/chat")
    with metrics.observe("llm"):
        pass
    assert fake.events[0]["request_id"] == "rid"
    assert fake.events[0]["feature"] == "/chat"
    metrics.clear_request()
    with metrics.observe("llm"):
        pass
    assert fake.events[1]["feature"] == "-"


def test_record_failure_is_swallowed():
    metrics.set_metrics_store(_FakeStore(boom=True))
    # Must not raise even though add_event raises.
    with metrics.observe("llm"):
        pass


def test_no_store_is_noop():
    metrics.set_metrics_store(None)
    with metrics.observe("llm") as o:
        o.prompt_tokens = 3
    # nothing to assert beyond "did not raise"


def test_observe_generator_exit_not_counted_as_error():
    # A consumer closing a streaming generator early throws GeneratorExit into
    # the observe() block. That is a client disconnect, not a failed call, so it
    # must NOT inflate the error rate.
    fake = _FakeStore()
    metrics.set_metrics_store(fake)

    def gen():
        with metrics.observe("llm") as o:
            o.completion_tokens = 1
            yield "a"
            yield "b"

    g = gen()
    next(g)
    g.close()  # raises GeneratorExit at the first yield
    assert len(fake.events) == 1
    assert fake.events[0]["status"] == "ok"
    assert fake.events[0]["error"] == ""

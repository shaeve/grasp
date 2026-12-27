"""The LLM choke-point records one observability event per call."""
from __future__ import annotations

import pytest

import generation.llm as llm
import generation.providers as providers
import monitoring.metrics as metrics


class _FakeStore:
    def __init__(self):
        self.events = []

    def add_event(self, e):
        self.events.append(e)


@pytest.fixture(autouse=True)
def _store():
    f = _FakeStore()
    metrics.set_metrics_store(f)
    metrics.clear_request()
    yield f
    metrics.set_metrics_store(None)
    metrics.clear_request()


def _register(monkeypatch, comp=None, strm=None):
    monkeypatch.setitem(
        providers.PROVIDERS, "fake",
        {"label": "F", "base_url": "http://fake", "complete": comp, "stream": strm},
    )


_CFG = {"provider": "fake", "model": "M", "api_key": "K", "base_url": None}


def test_complete_once_records_ok(monkeypatch, _store):
    _register(monkeypatch, comp=lambda *a: "OUT")
    assert llm.complete_once(_CFG, [{"role": "user", "content": "hi"}]) == "OUT"
    assert len(_store.events) == 1
    e = _store.events[0]
    assert e["kind"] == "llm" and e["status"] == "ok"
    assert e["provider"] == "fake" and e["model"] == "M"
    assert e["prompt_tokens"] > 0
    assert e["completion_tokens"] == metrics.estimate_tokens("OUT")


def test_complete_once_records_error_and_reraises(monkeypatch, _store):
    def boom(*a):
        raise RuntimeError("boom")

    _register(monkeypatch, comp=boom)
    with pytest.raises(RuntimeError):
        llm.complete_once(_CFG, [{"role": "user", "content": "hi"}])
    # one event for the whole call (not one per retry)
    assert len(_store.events) == 1
    assert _store.events[0]["status"] == "error"


def test_empty_key_records_error(_store):
    cfg = {"provider": "fake", "model": "M", "api_key": "", "base_url": None}
    with pytest.raises(RuntimeError):
        llm.complete_once(cfg, [{"role": "user", "content": "hi"}])
    assert len(_store.events) == 1
    assert _store.events[0]["status"] == "error"


def test_stream_records_completion_tokens(monkeypatch, _store):
    def strm(*a):
        yield "a"
        yield "b"

    _register(monkeypatch, strm=strm)
    monkeypatch.setattr(llm, "resolve_llm_config", lambda: dict(_CFG))
    assert list(llm.stream([{"role": "user", "content": "hi"}])) == ["a", "b"]
    assert len(_store.events) == 1
    e = _store.events[0]
    assert e["status"] == "ok"
    assert e["completion_tokens"] == metrics.estimate_tokens("ab")


def test_stream_error_mid_stream_records(monkeypatch, _store):
    def strm(*a):
        yield "a"
        raise RuntimeError("mid")

    _register(monkeypatch, strm=strm)
    monkeypatch.setattr(llm, "resolve_llm_config", lambda: dict(_CFG))
    with pytest.raises(RuntimeError):
        list(llm.stream([{"role": "user", "content": "hi"}]))
    assert _store.events and _store.events[-1]["status"] == "error"

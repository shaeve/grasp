"""complete()/stream() resolve the active config and dispatch to a provider."""
import pytest

import generation.llm as llm
import generation.providers as providers


def _register_fake(monkeypatch, record):
    def comp(messages, model, api_key, base_url, temperature, max_tokens):
        record.append((model, api_key, base_url, messages))
        return "OUT"

    def strm(messages, model, api_key, base_url, temperature, max_tokens):
        record.append(("stream", model))
        yield "a"
        yield "b"

    monkeypatch.setitem(
        providers.PROVIDERS, "fake",
        {"label": "F", "base_url": "http://fake", "complete": comp, "stream": strm},
    )


def test_complete_dispatches(monkeypatch):
    rec = []
    _register_fake(monkeypatch, rec)
    monkeypatch.setattr(
        llm, "resolve_llm_config",
        lambda: {"provider": "fake", "model": "M", "api_key": "K", "base_url": None},
    )
    assert llm.complete([{"role": "user", "content": "hi"}]) == "OUT"
    assert rec[0][0] == "M" and rec[0][1] == "K"
    assert rec[0][2] == "http://fake"  # provider default base_url used


def test_complete_model_override(monkeypatch):
    rec = []
    _register_fake(monkeypatch, rec)
    monkeypatch.setattr(
        llm, "resolve_llm_config",
        lambda: {"provider": "fake", "model": "M", "api_key": "K", "base_url": None},
    )
    llm.complete([{"role": "user", "content": "hi"}], model="OVERRIDE")
    assert rec[0][0] == "OVERRIDE"


def test_stream_dispatches(monkeypatch):
    rec = []
    _register_fake(monkeypatch, rec)
    monkeypatch.setattr(
        llm, "resolve_llm_config",
        lambda: {"provider": "fake", "model": "M", "api_key": "K", "base_url": None},
    )
    assert "".join(llm.stream([{"role": "user", "content": "hi"}])) == "ab"


def test_complete_once_uses_explicit_cfg(monkeypatch):
    rec = []
    _register_fake(monkeypatch, rec)
    out = llm.complete_once(
        {"provider": "fake", "model": "X", "api_key": "KEY2", "base_url": "http://ex"},
        [{"role": "user", "content": "hi"}],
    )
    assert out == "OUT" and rec[0][1] == "KEY2" and rec[0][2] == "http://ex"


def test_unknown_provider_raises(monkeypatch):
    monkeypatch.setattr(
        llm, "resolve_llm_config",
        lambda: {"provider": "nope", "model": "M", "api_key": "K", "base_url": None},
    )
    with pytest.raises(Exception):
        llm.complete([{"role": "user", "content": "hi"}])


def test_empty_key_raises(monkeypatch):
    _register_fake(monkeypatch, [])
    with pytest.raises(RuntimeError):
        llm.complete_once(
            {"provider": "fake", "model": "M", "api_key": "", "base_url": None},
            [{"role": "user", "content": "hi"}],
        )

"""Tests for the single LLM choke-point (generation/llm.py).

complete() now resolves the active provider config and dispatches to a
registry adapter (see test_llm_dispatch for the dispatch/override/error cases).
These cover the retry-once behavior and the end-to-end return through a fake
provider under the resolved config.
"""
import pytest

import generation.llm as llm
import generation.providers as providers


def _register(monkeypatch, fn):
    monkeypatch.setitem(
        providers.PROVIDERS, "fake",
        {"label": "F", "base_url": None, "complete": fn, "stream": fn},
    )
    monkeypatch.setattr(
        llm, "resolve_llm_config",
        lambda: {"provider": "fake", "model": "m", "api_key": "k", "base_url": None},
    )


def test_complete_returns_content(monkeypatch):
    _register(monkeypatch, lambda *a, **k: "hello")
    assert llm.complete([{"role": "user", "content": "hi"}]) == "hello"


def test_complete_raises_without_key(monkeypatch):
    monkeypatch.setattr(
        llm, "resolve_llm_config",
        lambda: {"provider": "fake", "model": "m", "api_key": "", "base_url": None},
    )
    with pytest.raises(RuntimeError):
        llm.complete([{"role": "user", "content": "hi"}])


def test_complete_retries_once_then_succeeds(monkeypatch):
    calls = {"n": 0}

    def flaky(messages, model, api_key, base_url, temperature, max_tokens):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("transient boom")
        return "ok"

    _register(monkeypatch, flaky)
    assert llm.complete([{"role": "user", "content": "hi"}]) == "ok"
    assert calls["n"] == 2

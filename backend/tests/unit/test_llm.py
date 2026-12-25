"""Tests for the single LLM choke-point (generation/llm.py)."""
import pytest

from generation import llm


class _Resp:
    def __init__(self, content):
        self.choices = [
            type("C", (), {"message": type("M", (), {"content": content})()})()
        ]


class _FakeClient:
    """Stands in for the Groq client: .chat.completions.create(...)."""

    def __init__(self, reply="hello", fail_times=0):
        self.reply = reply
        self.fail_times = fail_times
        self.calls = 0
        self.chat = self
        self.completions = self

    def create(self, **kwargs):
        self.calls += 1
        if self.calls <= self.fail_times:
            raise RuntimeError("transient boom")
        return _Resp(self.reply)


def test_complete_returns_content(monkeypatch):
    fake = _FakeClient(reply="hello")
    monkeypatch.setattr(llm, "get_client", lambda: fake)
    assert llm.complete([{"role": "user", "content": "hi"}]) == "hello"


def test_complete_raises_without_client(monkeypatch):
    monkeypatch.setattr(llm, "get_client", lambda: None)
    with pytest.raises(RuntimeError):
        llm.complete([{"role": "user", "content": "hi"}])


def test_complete_retries_once_then_succeeds(monkeypatch):
    fake = _FakeClient(fail_times=1, reply="ok")
    monkeypatch.setattr(llm, "get_client", lambda: fake)
    assert llm.complete([{"role": "user", "content": "hi"}]) == "ok"
    assert fake.calls == 2

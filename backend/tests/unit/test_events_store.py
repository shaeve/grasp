"""Observability events: add_event / list_events / get_event_summary.

These exercise the new `events` table on SQLiteStore against a temp DB, with no
Chroma, no network, and no LLM.
"""
from __future__ import annotations

from typing import Any

from stores.sqlite_store import SQLiteStore


def _store(tmp_path) -> SQLiteStore:
    return SQLiteStore(tmp_path / "s.sqlite3")


def _event(**over: Any) -> dict[str, Any]:
    base = {
        "ts": "2026-01-01T00:00:00+00:00",
        "request_id": "rid",
        "kind": "llm",
        "feature": "/chat",
        "provider": "groq",
        "model": "m",
        "latency_ms": 10,
        "prompt_tokens": 3,
        "completion_tokens": 4,
        "cost_usd": 0.0,
        "status": "ok",
        "error": "",
        "extra": {},
    }
    base.update(over)
    return base


def test_add_and_list_events_newest_first(tmp_path):
    s = _store(tmp_path)
    s.add_event(_event(ts="2026-01-01T00:00:00+00:00", extra={"n_chunks": 2}))
    s.add_event(_event(ts="2026-01-02T00:00:00+00:00", kind="retrieval", extra={"n_chunks": 5}))
    rows = s.list_events()
    assert len(rows) == 2
    # newest (last inserted) first
    assert rows[0]["kind"] == "retrieval"
    assert rows[0]["extra"] == {"n_chunks": 5}
    assert isinstance(rows[0]["extra"], dict)
    assert rows[1]["kind"] == "llm"


def test_list_events_respects_limit(tmp_path):
    s = _store(tmp_path)
    for i in range(3):
        s.add_event(_event(latency_ms=i))
    assert len(s.list_events(limit=2)) == 2


def test_summary_empty_is_zeros(tmp_path):
    s = _store(tmp_path)
    summ = s.get_event_summary()
    assert summ["total"] == 0
    assert summ["error_rate"] == 0.0
    assert summ["span"] == {"first": None, "last": None}
    assert summ["tokens"] == {"prompt": 0, "completion": 0, "total": 0}
    assert summ["cost_usd"] == 0.0


def test_summary_aggregates(tmp_path):
    s = _store(tmp_path)
    s.add_event(_event(kind="llm", feature="/chat", status="ok",
                        prompt_tokens=10, completion_tokens=5, cost_usd=0.0, latency_ms=20))
    s.add_event(_event(kind="llm", feature="/chat", status="error", error="RuntimeError",
                        prompt_tokens=2, completion_tokens=0, cost_usd=0.0, latency_ms=40))
    s.add_event(_event(kind="retrieval", feature="/chat", status="ok",
                        prompt_tokens=0, completion_tokens=0, latency_ms=5, extra={"n_chunks": 6}))
    summ = s.get_event_summary()
    assert summ["total"] == 3
    assert summ["by_kind"] == {"llm": 2, "retrieval": 1}
    assert summ["ok"] == 2
    assert summ["errors"] == 1
    assert round(summ["error_rate"], 4) == round(1 / 3, 4)
    assert summ["tokens"] == {"prompt": 12, "completion": 5, "total": 17}
    feats = {f["feature"]: f for f in summ["by_feature"]}
    assert feats["/chat"]["count"] == 3
    assert feats["/chat"]["errors"] == 1
    assert "p50_ms" in feats["/chat"] and "p95_ms" in feats["/chat"]


def test_summary_percentiles(tmp_path):
    s = _store(tmp_path)
    for lat in (10, 20, 30, 40, 100):
        s.add_event(_event(kind="llm", latency_ms=lat))
    summ = s.get_event_summary()
    # nearest-rank: p50 of 5 values -> 3rd (30), p95 -> 5th (100)
    assert summ["latency_ms"]["llm"]["p50"] == 30.0
    assert summ["latency_ms"]["llm"]["p95"] == 100.0

"""Observability endpoints: /observability/summary and /observability/events."""
import os
import tempfile

_TMP = tempfile.mkdtemp(prefix="obs-endpoints-")
os.environ["CHROMA_PERSIST_DIR"] = _TMP
os.environ["STATE_DB_PATH"] = os.path.join(_TMP, "state.sqlite3")
os.environ["UPLOAD_DIR"] = os.path.join(_TMP, "uploads")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import main  # noqa: E402
import monitoring.metrics as metrics  # noqa: E402
from stores.sqlite_store import SQLiteStore  # noqa: E402


@pytest.fixture
def ctx(tmp_path, monkeypatch):
    store = SQLiteStore(tmp_path / "s.sqlite3")
    monkeypatch.setattr(main, "store", store)
    metrics.set_metrics_store(store)
    yield store, TestClient(main.app)
    metrics.set_metrics_store(None)


def _event(**over):
    base = {
        "ts": "2026-01-01T00:00:00+00:00", "request_id": "r", "kind": "llm",
        "feature": "/chat", "provider": "groq", "model": "m", "latency_ms": 1,
        "prompt_tokens": 1, "completion_tokens": 1, "cost_usd": 0.0,
        "status": "ok", "error": "", "extra": {},
    }
    base.update(over)
    return base


def test_summary_endpoint_empty(ctx):
    _store, client = ctx
    r = client.get("/observability/summary")
    assert r.status_code == 200
    data = r.json()
    assert "total" in data
    assert "cache" in data
    assert set(data["cache"]) >= {"hits", "misses", "hit_rate"}


def test_events_endpoint_clamps_limit(ctx):
    _store, client = ctx
    assert client.get("/observability/events?limit=9999").status_code == 200
    assert client.get("/observability/events?limit=0").status_code == 200


def test_events_endpoint_returns_added(ctx):
    store, client = ctx
    store.add_event(_event())
    data = client.get("/observability/events").json()
    assert any(e["kind"] == "llm" for e in data["events"])

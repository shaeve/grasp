"""The retrieval choke-point records one observability event per call.

Uses RetrievalServiceV2.__new__ (no Chroma) and monkeypatches the inner
`_query_impl` / `_query_folder_impl` so no heavy dependencies load.
"""
from __future__ import annotations

import pytest

import monitoring.metrics as metrics
from retrieval.service import RetrievalServiceV2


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


def _svc() -> RetrievalServiceV2:
    return RetrievalServiceV2.__new__(RetrievalServiceV2)


def test_query_records_n_chunks(_store):
    svc = _svc()
    svc._query_impl = lambda *a, **k: [{}, {}, {}]
    out = svc.query(book_id="b", query="q")
    assert out == [{}, {}, {}]
    assert len(_store.events) == 1
    e = _store.events[0]
    assert e["kind"] == "retrieval" and e["status"] == "ok"
    assert e["extra"]["n_chunks"] == 3


def test_query_error_records_and_reraises(_store):
    svc = _svc()

    def boom(*a, **k):
        raise RuntimeError("x")

    svc._query_impl = boom
    with pytest.raises(RuntimeError):
        svc.query(book_id="b", query="q")
    assert _store.events[-1]["status"] == "error"
    assert _store.events[-1]["kind"] == "retrieval"


def test_query_folder_records(_store):
    svc = _svc()
    svc._query_folder_impl = lambda *a, **k: [{}, {}]
    out = svc.query_folder(["b1", "b2"], "q")
    assert out == [{}, {}]
    assert _store.events[-1]["kind"] == "retrieval"
    assert _store.events[-1]["extra"]["n_chunks"] == 2

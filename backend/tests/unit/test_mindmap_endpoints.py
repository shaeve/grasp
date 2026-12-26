"""Tests for the mindmap endpoints and delete cleanup."""
import os
import tempfile

_TMP = tempfile.mkdtemp(prefix="mindmap-endpoints-")
os.environ["CHROMA_PERSIST_DIR"] = _TMP
os.environ["STATE_DB_PATH"] = os.path.join(_TMP, "state.sqlite3")
os.environ["UPLOAD_DIR"] = os.path.join(_TMP, "uploads")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import main  # noqa: E402
from stores.sqlite_store import SQLiteStore  # noqa: E402

BOOK = {
    "book_id": "b",
    "book_summary": {"title": "T"},
    "chapters": [{"number": 1, "title": "A"}],
}
GRAPH = {
    "nodes": [{"id": "a", "label": "A", "chapter": 1}],
    "edges": [],
    "source_chapters": [1],
    "warnings": [],
}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "store", SQLiteStore(tmp_path / "s.sqlite3"))
    return TestClient(main.app)


def test_generate_unknown_book_404(client, monkeypatch):
    monkeypatch.setattr(main.ingestion, "get_book", lambda b: None)
    assert client.post("/mindmap/generate", json={"book_id": "x"}).status_code == 404


def test_generate_then_get_roundtrips(client, monkeypatch):
    monkeypatch.setattr(main.ingestion, "get_book", lambda b: BOOK)
    monkeypatch.setattr(main.mindmap_engine, "generate", lambda *a, **k: GRAPH)
    r = client.post("/mindmap/generate", json={"book_id": "b"})
    assert r.status_code == 200
    assert r.json()["nodes"] == GRAPH["nodes"]
    assert client.get("/mindmap/b").json()["nodes"] == GRAPH["nodes"]


def test_cached_unless_force(client, monkeypatch):
    monkeypatch.setattr(main.ingestion, "get_book", lambda b: BOOK)
    calls = []
    monkeypatch.setattr(
        main.mindmap_engine,
        "generate",
        lambda *a, **k: calls.append(1) or {"nodes": [], "edges": []},
    )
    client.post("/mindmap/generate", json={"book_id": "b"})
    client.post("/mindmap/generate", json={"book_id": "b"})  # cached
    client.post("/mindmap/generate", json={"book_id": "b", "force": True})  # regen
    assert len(calls) == 2


def test_get_absent_404(client):
    assert client.get("/mindmap/nope").status_code == 404


def test_delete_book_removes_mindmap(client):
    main.ingestion.legacy.books_meta["mbk"] = {"book_id": "mbk", "collection": "none"}
    main.store.put_mindmap("mbk", {"nodes": [], "edges": []})
    assert client.delete("/book/mbk").status_code == 200
    assert client.get("/mindmap/mbk").status_code == 404

"""Tests for the notes endpoints (POST /notes/generate, GET /notes/{book_id}).

Env is pointed at a throwaway dir BEFORE importing `main`, so the app's Chroma
client and state DB are fresh and isolated (no pollution of real data, no lock
contention with a running dev server).
"""
import os
import tempfile

_TMP = tempfile.mkdtemp(prefix="notes-endpoints-")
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


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "store", SQLiteStore(tmp_path / "s.sqlite3"))
    return TestClient(main.app)


def test_get_notes_404_before_generation(client):
    assert client.get("/notes/nope").status_code == 404


def test_generate_unknown_book_404(client, monkeypatch):
    monkeypatch.setattr(main.ingestion, "get_book", lambda b: None)
    assert client.post("/notes/generate", json={"book_id": "x"}).status_code == 404


def test_generate_then_get_roundtrips(client, monkeypatch):
    monkeypatch.setattr(main.ingestion, "get_book", lambda b: BOOK)
    monkeypatch.setattr(
        main.notes_engine,
        "generate_notes",
        lambda book, fetch: {"book_id": "b", "title": "T", "sections": []},
    )
    gen = client.post("/notes/generate", json={"book_id": "b"})
    assert gen.status_code == 200
    assert gen.json()["title"] == "T"
    got = client.get("/notes/b")
    assert got.status_code == 200
    assert got.json()["title"] == "T"


def test_generate_returns_cached_without_regenerating(client, monkeypatch):
    monkeypatch.setattr(main.ingestion, "get_book", lambda b: BOOK)
    main.store.put_notes("b", {"book_id": "b", "title": "stored"})
    calls = {"n": 0}

    def _gen(book, fetch):
        calls["n"] += 1
        return {"book_id": "b", "title": "fresh"}
    monkeypatch.setattr(main.notes_engine, "generate_notes", _gen)
    out = client.post("/notes/generate", json={"book_id": "b"})
    assert out.json()["title"] == "stored"
    assert calls["n"] == 0


def test_force_regenerates_even_when_stored(client, monkeypatch):
    monkeypatch.setattr(main.ingestion, "get_book", lambda b: BOOK)
    main.store.put_notes("b", {"book_id": "b", "title": "stored"})
    monkeypatch.setattr(
        main.notes_engine,
        "generate_notes",
        lambda book, fetch: {"book_id": "b", "title": "fresh"},
    )
    out = client.post("/notes/generate", json={"book_id": "b", "force": True})
    assert out.json()["title"] == "fresh"
    assert main.store.get_notes("b")["title"] == "fresh"

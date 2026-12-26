"""Tests for the flashcards endpoints and delete cleanup.

Env is pointed at a throwaway dir BEFORE importing `main` (eager heavy import),
and `main.store` is swapped for a tmp SQLiteStore per test.
"""
import os
import tempfile

_TMP = tempfile.mkdtemp(prefix="flashcards-endpoints-")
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


def test_generate_unknown_book_404(client, monkeypatch):
    monkeypatch.setattr(main.ingestion, "get_book", lambda b: None)
    r = client.post("/flashcards/generate", json={"book_id": "x", "chapter": 1})
    assert r.status_code == 404


def test_generate_then_get_roundtrips(client, monkeypatch):
    monkeypatch.setattr(main.ingestion, "get_book", lambda b: BOOK)
    monkeypatch.setattr(main.retriever, "get_chapter_chunks", lambda b, c: [{"text": "x"}])
    monkeypatch.setattr(
        main.flashcards_engine, "generate", lambda **k: [{"front": "f", "back": "b"}]
    )
    r = client.post("/flashcards/generate", json={"book_id": "b", "chapter": 1})
    assert r.status_code == 200
    assert r.json()["cards"] == [{"front": "f", "back": "b"}]
    g = client.get("/flashcards/b/1")
    assert g.status_code == 200
    assert g.json()["cards"] == [{"front": "f", "back": "b"}]


def test_get_absent_404(client):
    assert client.get("/flashcards/b/9").status_code == 404


def test_cached_unless_force(client, monkeypatch):
    monkeypatch.setattr(main.ingestion, "get_book", lambda b: BOOK)
    monkeypatch.setattr(main.retriever, "get_chapter_chunks", lambda b, c: [{"text": "x"}])
    calls = []

    def gen(**k):
        calls.append(1)
        return [{"front": str(len(calls)), "back": "b"}]

    monkeypatch.setattr(main.flashcards_engine, "generate", gen)
    client.post("/flashcards/generate", json={"book_id": "b", "chapter": 1})
    client.post("/flashcards/generate", json={"book_id": "b", "chapter": 1})  # cached
    client.post(
        "/flashcards/generate", json={"book_id": "b", "chapter": 1, "force": True}
    )  # regen
    assert len(calls) == 2


def test_delete_book_removes_flashcards(client, monkeypatch):
    main.ingestion.legacy.books_meta["fbk"] = {
        "book_id": "fbk",
        "collection": "none",
    }
    main.store.put_flashcards("fbk", 1, [{"front": "f", "back": "b"}])
    assert client.delete("/book/fbk").status_code == 200
    assert client.get("/flashcards/fbk/1").status_code == 404

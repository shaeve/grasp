"""Tests for the folder endpoints (CRUD, membership, chat, notes) + cascade."""
import os
import tempfile

_TMP = tempfile.mkdtemp(prefix="folder-endpoints-")
os.environ["CHROMA_PERSIST_DIR"] = _TMP
os.environ["STATE_DB_PATH"] = os.path.join(_TMP, "state.sqlite3")
os.environ["UPLOAD_DIR"] = os.path.join(_TMP, "uploads")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import main  # noqa: E402
from stores.sqlite_store import SQLiteStore  # noqa: E402

BOOK = {"book_id": "b", "book_summary": {"title": "T"}, "chapters": []}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "store", SQLiteStore(tmp_path / "s.sqlite3"))
    return TestClient(main.app)


# ---- Task 2: CRUD + membership --------------------------------------------

def test_create_and_get_folder(client):
    fid = client.post("/folders", json={"name": "F"}).json()["id"]
    assert client.get(f"/folders/{fid}").json()["name"] == "F"


def test_get_unknown_folder_404(client):
    assert client.get("/folders/nope").status_code == 404


def test_add_member_requires_known_book(client, monkeypatch):
    fid = client.post("/folders", json={"name": "F"}).json()["id"]
    monkeypatch.setattr(main.ingestion, "get_book", lambda b: None)
    assert client.post(f"/folders/{fid}/members", json={"book_id": "x"}).status_code == 404
    monkeypatch.setattr(main.ingestion, "get_book", lambda b: {**BOOK, "book_id": b})
    client.post(f"/folders/{fid}/members", json={"book_id": "x"})
    assert "x" in client.get(f"/folders/{fid}").json()["book_ids"]


def test_remove_member_and_delete_folder(client, monkeypatch):
    monkeypatch.setattr(main.ingestion, "get_book", lambda b: {**BOOK, "book_id": b})
    fid = client.post("/folders", json={"name": "F"}).json()["id"]
    client.post(f"/folders/{fid}/members", json={"book_id": "x"})
    client.request("DELETE", f"/folders/{fid}/members/x")
    assert client.get(f"/folders/{fid}").json()["book_ids"] == []
    assert client.request("DELETE", f"/folders/{fid}").status_code == 200
    assert client.get(f"/folders/{fid}").status_code == 404


def test_delete_book_removes_from_folders(client, monkeypatch):
    monkeypatch.setattr(main.ingestion, "get_book", lambda b: {**BOOK, "book_id": b})
    fid = client.post("/folders", json={"name": "F"}).json()["id"]
    client.post(f"/folders/{fid}/members", json={"book_id": "delme"})
    main.ingestion.legacy.books_meta["delme"] = {"book_id": "delme", "collection": "none"}
    client.delete("/book/delme")
    assert client.get(f"/folders/{fid}").json()["book_ids"] == []


# ---- Task 3: folder chat ---------------------------------------------------

def test_folder_chat_unknown_404(client):
    assert client.post("/folders/nope/chat", json={"message": "hi"}).status_code == 404


def test_folder_chat_empty_folder(client):
    fid = client.post("/folders", json={"name": "F"}).json()["id"]
    r = client.post(f"/folders/{fid}/chat", json={"message": "hi"})
    assert r.status_code == 200 and r.json()["citations"] == []


def test_folder_chat_answers(client, monkeypatch):
    fid = client.post("/folders", json={"name": "F"}).json()["id"]
    main.store.add_folder_member(fid, "b1")
    monkeypatch.setattr(
        main.retriever, "query_folder",
        lambda ids, q, k=8: [{"text": "x", "metadata": {"book_title": "B1"}}],
    )
    monkeypatch.setattr(
        main.professor, "answer",
        lambda **k: ("ANS [Source: B1]", [{"source": "B1"}], []),
    )
    r = client.post(f"/folders/{fid}/chat", json={"message": "hi"})
    assert r.status_code == 200 and r.json()["answer"]


# ---- Task 4: folder notes endpoints ---------------------------------------

def test_folder_notes_unknown_404(client):
    assert client.post("/folders/nope/notes/generate").status_code == 404
    assert client.get("/folders/nope/notes").status_code == 404


def test_folder_notes_roundtrip_and_cache(client, monkeypatch):
    monkeypatch.setattr(main.ingestion, "get_book", lambda b: {**BOOK, "book_id": b})
    fid = client.post("/folders", json={"name": "F"}).json()["id"]
    main.store.add_folder_member(fid, "a")
    calls = []
    monkeypatch.setattr(
        main, "build_folder_notes",
        lambda name, books, make: calls.append(1)
        or {"name": name, "sources": [], "warnings": []},
    )
    client.post(f"/folders/{fid}/notes/generate")
    client.post(f"/folders/{fid}/notes/generate")  # cached
    client.post(f"/folders/{fid}/notes/generate", json={"force": True})  # regen
    assert len(calls) == 2
    assert client.get(f"/folders/{fid}/notes").json()["name"] == "F"

"""Tests for deleting a source: DELETE /book/{id} + its cleanup primitives.

Env is pointed at a throwaway dir BEFORE any `import main` (done lazily in the
`client` fixture, so the pure-unit tests below don't pay the heavy import).
"""
import os
import tempfile

_TMP = tempfile.mkdtemp(prefix="delete-book-")
os.environ["CHROMA_PERSIST_DIR"] = _TMP
os.environ["STATE_DB_PATH"] = os.path.join(_TMP, "state.sqlite3")
os.environ["UPLOAD_DIR"] = os.path.join(_TMP, "uploads")

import pytest  # noqa: E402

from retrieval.bm25 import BM25Index, BM25Store  # noqa: E402
from stores.sqlite_store import SQLiteStore  # noqa: E402


# ---- pure primitives (no `main` import) ----------------------------------
def test_bm25_delete_removes_index(tmp_path):
    s = BM25Store(db_path=tmp_path / "b.sqlite3")
    s.put("bk", BM25Index(chunk_ids=["c0"], texts=["hello world"], metadatas=[{}]))
    assert s.get("bk") is not None
    s.delete("bk")
    assert s.get("bk") is None


def test_delete_notes(tmp_path):
    s = SQLiteStore(db_path=tmp_path / "s.sqlite3")
    s.put_notes("bk", {"ok": 1})
    s.delete_notes("bk")
    assert s.get_notes("bk") is None


def test_delete_quizzes_for_book_scopes_by_book(tmp_path):
    s = SQLiteStore(db_path=tmp_path / "s.sqlite3")
    s.put_quiz("q1", {"book_id": "A"})
    s.put_quiz("q2", {"book_id": "B"})
    n = s.delete_quizzes_for_book("A")
    assert n == 1
    assert s.get_quiz("q1") is None
    assert s.get_quiz("q2") is not None


# ---- endpoint (lazy `main` import) ---------------------------------------
@pytest.fixture
def mainmod():
    import main

    return main


@pytest.fixture
def client(mainmod):
    from fastapi.testclient import TestClient

    return TestClient(mainmod.app)


def test_delete_unknown_book_404(client):
    assert client.delete("/book/nope").status_code == 404


def test_delete_known_book_removes_it(client, mainmod):
    mainmod.ingestion.legacy.books_meta["testbk"] = {
        "book_id": "testbk",
        "collection": "missing_coll",
    }
    r = client.delete("/book/testbk")
    assert r.status_code == 200
    assert r.json()["deleted"] == "testbk"
    assert mainmod.ingestion.get_book("testbk") is None

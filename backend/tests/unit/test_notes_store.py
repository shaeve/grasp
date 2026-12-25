"""Tests for notes persistence in SQLiteStore."""
from stores.sqlite_store import SQLiteStore


def test_get_notes_absent_returns_none(tmp_path):
    store = SQLiteStore(tmp_path / "s.sqlite3")
    assert store.get_notes("bk1") is None


def test_put_then_get_notes(tmp_path):
    store = SQLiteStore(tmp_path / "s.sqlite3")
    store.put_notes("bk1", {"title": "T", "sections": []})
    assert store.get_notes("bk1")["title"] == "T"


def test_put_notes_upserts(tmp_path):
    store = SQLiteStore(tmp_path / "s.sqlite3")
    store.put_notes("bk1", {"title": "first"})
    store.put_notes("bk1", {"title": "second"})
    assert store.get_notes("bk1")["title"] == "second"

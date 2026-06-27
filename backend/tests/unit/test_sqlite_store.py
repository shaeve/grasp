"""Unit tests for the SQLite session/quiz store."""

from stores.sqlite_store import SQLiteStore


def test_session_round_trip_and_missing(tmp_path):
    store = SQLiteStore(tmp_path / "state.sqlite3")
    assert store.get_session("missing") == []  # absent -> empty history

    history = [
        {"role": "user", "content": "hi"},
        {"role": "assistant", "content": "hello"},
    ]
    store.put_session("s1", history)
    assert store.get_session("s1") == history


def test_session_upsert_overwrites(tmp_path):
    store = SQLiteStore(tmp_path / "state.sqlite3")
    store.put_session("s1", [{"role": "user", "content": "a"}])
    store.put_session("s1", [{"role": "user", "content": "b"}])
    assert store.get_session("s1") == [{"role": "user", "content": "b"}]


def test_quiz_round_trip_and_missing(tmp_path):
    store = SQLiteStore(tmp_path / "state.sqlite3")
    assert store.get_quiz("missing") is None

    payload = {"quiz_id": "q1", "questions": [{"question_id": 1, "question": "?"}]}
    store.put_quiz("q1", payload)
    assert store.get_quiz("q1") == payload


def test_persists_across_instances(tmp_path):
    db = tmp_path / "state.sqlite3"
    SQLiteStore(db).put_session("s1", [{"role": "user", "content": "persist"}])
    # A fresh store on the same file (simulating a reload / new worker) sees it.
    reopened = SQLiteStore(db)
    assert reopened.get_session("s1") == [{"role": "user", "content": "persist"}]

"""Unit tests for FlashcardsEngine and the SQLite flashcards storage.

No `import main` here — the engine takes an injected completion callable and the
store takes a tmp db_path, so these stay fast and isolated.
"""
from flashcards_engine import FlashcardsEngine
from stores.sqlite_store import SQLiteStore

CH = [{"text": "A saltglass hull is forged from fused sea-glass; a stormwood hull is grown."}]


def _engine(reply):
    return FlashcardsEngine(completion=lambda *a, **k: reply)


def test_generate_parses_front_back():
    cards = _engine('[{"front":"Q1","back":"A1"},{"front":"Q2","back":"A2"}]').generate(
        "B", 2, "T", CH
    )
    assert cards == [
        {"front": "Q1", "back": "A1"},
        {"front": "Q2", "back": "A2"},
    ]


def test_generate_caps_count():
    reply = "[" + ",".join('{"front":"f","back":"b"}' for _ in range(20)) + "]"
    assert len(_engine(reply).generate("B", 2, "T", CH, count=5)) == 5


def test_generate_drops_incomplete_cards():
    cards = _engine(
        '[{"front":"ok","back":"y"},{"front":"nob"},{"back":"nofront"}]'
    ).generate("B", 2, "T", CH)
    assert cards == [{"front": "ok", "back": "y"}]


def test_generate_bad_json_returns_empty():
    assert _engine("sorry, here are cards:").generate("B", 2, "T", CH) == []


def test_generate_empty_chunks_returns_empty():
    calls = []
    eng = FlashcardsEngine(completion=lambda *a, **k: calls.append(1) or "[]")
    assert eng.generate("B", 2, "T", []) == []
    assert calls == []


def test_generate_swallows_completion_error():
    def boom(*a, **k):
        raise RuntimeError("api down")

    assert FlashcardsEngine(completion=boom).generate("B", 2, "T", CH) == []


def test_flashcards_store_roundtrip(tmp_path):
    s = SQLiteStore(db_path=tmp_path / "s.sqlite3")
    s.put_flashcards("bk", 1, [{"front": "f", "back": "b"}])
    assert s.get_flashcards("bk", 1) == [{"front": "f", "back": "b"}]
    assert s.get_flashcards("bk", 2) is None


def test_delete_flashcards_for_book_scopes(tmp_path):
    s = SQLiteStore(db_path=tmp_path / "s.sqlite3")
    s.put_flashcards("A", 1, [{"front": "f", "back": "b"}])
    s.put_flashcards("A", 2, [{"front": "f", "back": "b"}])
    s.put_flashcards("B", 1, [{"front": "f", "back": "b"}])
    assert s.delete_flashcards_for_book("A") == 2
    assert s.get_flashcards("A", 1) is None
    assert s.get_flashcards("B", 1) is not None

"""Tests for NotesEngine map-reduce (notes_engine.py).

`complete` is monkeypatched at module scope. The fake distinguishes the reduce
call (its prompt asks for a JSON glossary with "key_terms") from the per-chapter
map calls.
"""
import pytest

import notes_engine as ne
from notes_engine import NotesEngine

BOOK = {
    "book_id": "b",
    "book_summary": {"title": "T"},
    "chapters": [{"number": 1, "title": "A"}, {"number": 2, "title": "B"}],
}


def _chunks(_chapter):
    return [{"text": "source text", "metadata": {"chapter_number": 1}}]


def _is_reduce(messages):
    return "key_terms" in messages[-1]["content"].lower()


def test_generate_notes_covers_all_chapters(monkeypatch):
    def fake(messages, **kw):
        if _is_reduce(messages):
            return '{"hook":"H","key_terms":[{"term":"Drift","definition":"d"}]}'
        return "## Section\n- a **point**"
    monkeypatch.setattr(ne, "complete", fake)
    env = NotesEngine().generate_notes(BOOK, _chunks)
    assert [s["chapter"] for s in env["sections"]] == [1, 2]
    assert env["key_terms"][0]["term"] == "Drift"
    assert env["hook"] == "H"
    assert env["book_id"] == "b"
    assert env["source_chapters"] == [1, 2]


def test_empty_chapter_skipped(monkeypatch):
    calls = []

    def fake(messages, **kw):
        calls.append(messages)
        if _is_reduce(messages):
            return '{"hook":"H","key_terms":[]}'
        return "## S\n- p"
    monkeypatch.setattr(ne, "complete", fake)

    def chunks(chapter):
        return [] if chapter == 2 else [{"text": "x", "metadata": {}}]
    env = NotesEngine().generate_notes(BOOK, chunks)
    assert [s["chapter"] for s in env["sections"]] == [1]
    assert len(calls) == 2  # 1 map (ch1) + 1 reduce; no map call for empty ch2


def test_one_chapter_failure_records_warning(monkeypatch):
    def fake(messages, **kw):
        content = messages[-1]["content"].lower()
        if "key_terms" in content:
            return '{"hook":"H","key_terms":[]}'
        if "chapter 2" in content:
            raise RuntimeError("boom")
        return "## S\n- p"
    monkeypatch.setattr(ne, "complete", fake)
    env = NotesEngine().generate_notes(BOOK, _chunks)
    assert [s["chapter"] for s in env["sections"]] == [1]
    assert env["warnings"]


def test_all_chapters_fail_raises(monkeypatch):
    def fake(messages, **kw):
        if _is_reduce(messages):
            return '{"hook":"","key_terms":[]}'
        raise RuntimeError("boom")
    monkeypatch.setattr(ne, "complete", fake)
    with pytest.raises(RuntimeError):
        NotesEngine().generate_notes(BOOK, _chunks)


def test_malformed_reduce_json_yields_empty_glossary(monkeypatch):
    def fake(messages, **kw):
        if _is_reduce(messages):
            return "not json at all"
        return "## S\n- p"
    monkeypatch.setattr(ne, "complete", fake)
    env = NotesEngine().generate_notes(BOOK, _chunks)
    assert env["key_terms"] == []


def test_reduce_failure_degrades_not_raises(monkeypatch):
    """Every section succeeds but the reduce (glossary) call raises -> the note
    is still returned with an empty glossary + a warning, not thrown away."""
    def fake(messages, **kw):
        if _is_reduce(messages):
            raise RuntimeError("reduce boom")
        return "## S\n- p"
    monkeypatch.setattr(ne, "complete", fake)
    env = NotesEngine().generate_notes(BOOK, _chunks)
    assert [s["chapter"] for s in env["sections"]] == [1, 2]
    assert env["hook"] == ""
    assert env["key_terms"] == []
    assert env["warnings"]


def test_oversized_chunks_are_truncated():
    big = [{"text": "x" * 5000, "metadata": {}} for _ in range(10)]
    formatted = NotesEngine()._format_chunks(big, max_chars=8000)
    assert len(formatted) <= 8000

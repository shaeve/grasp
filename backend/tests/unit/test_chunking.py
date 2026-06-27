"""Unit tests for section-bounded chunking."""

from ingestion.chunking import chunk_doctree
from ingestion.parsers.base import DocTree, Section


def test_chunks_never_cross_section_boundaries():
    s1 = Section(heading="A", level=1, page_start=1, page_end=1, text="alpha " * 60)
    s2 = Section(heading="B", level=1, page_start=2, page_end=2, text="beta " * 60)
    chunks = chunk_doctree(DocTree(sections=[s1, s2]), target_tokens=20, overlap=5)
    for c in chunks:
        assert ("alpha" in c.text) ^ ("beta" in c.text)  # exactly one section
    assert {c.heading for c in chunks} == {"A", "B"}


def test_short_section_still_emits_one_chunk():
    s = Section(heading="S", level=1, page_start=1, page_end=1, text="just a few words")
    chunks = chunk_doctree(DocTree(sections=[s]), target_tokens=512, overlap=64)
    assert len(chunks) == 1
    assert chunks[0].token_count > 0
    assert chunks[0].section_path == ["S"]


def test_long_section_splits_and_keeps_page_span():
    text = " ".join(f"word{i}" for i in range(400))
    s = Section(heading="L", level=1, page_start=1, page_end=3, text=text)
    chunks = chunk_doctree(DocTree(sections=[s]), target_tokens=100, overlap=20)
    assert len(chunks) >= 2
    assert all(c.page_start == 1 and c.page_end == 3 for c in chunks)


def test_empty_section_is_skipped():
    s = Section(heading="Empty", level=1, page_start=1, page_end=1, text="   ")
    assert chunk_doctree(DocTree(sections=[s])) == []

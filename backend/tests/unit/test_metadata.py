"""Unit tests for chunk metadata + chapter derivation."""

from ingestion.chunking import Chunk
from ingestion.metadata import (
    build_chapters,
    build_metadata,
    chapter_lookup,
    chunk_id,
    content_hash,
    resolve_chapter,
    section_path_str,
)
from ingestion.parsers.base import DocTree, Section


def _tree() -> DocTree:
    """Mimic Docling: a level-0 title with level-1 chapters nested under it."""
    sub = Section(heading="Background", level=2, page_start=2, page_end=3, text="y")
    ch1 = Section(
        heading="Chapter 1: Intro", level=1, page_start=1, page_end=3, text="x",
        children=[sub],
    )
    ch2 = Section(heading="Chapter 2: Methods", level=1, page_start=4, page_end=9, text="z")
    title = Section(
        heading="My Book", level=0, page_start=1, page_end=9, text="intro",
        children=[ch1, ch2],
    )
    return DocTree(sections=[title])


def test_chunk_id_stable_and_content_hash_len():
    assert chunk_id("abc") == chunk_id("abc")
    assert len(content_hash("abc")) == 64


def test_section_path_str_skips_empty():
    assert section_path_str(["A", "", "B"]) == "A > B"


def test_build_chapters_uses_level1_headings():
    chapters = build_chapters(_tree())
    assert [c["number"] for c in chapters] == [1, 2]
    assert chapters[0]["title"] == "Intro"  # "Chapter 1:" prefix stripped


def test_resolve_chapter_from_path_and_front_matter_default():
    lookup = chapter_lookup(_tree())
    num, _title = resolve_chapter(
        ["My Book", "Chapter 1: Intro", "Background"], lookup
    )
    assert num == 1
    assert resolve_chapter(["My Book"], lookup) == (0, "Front Matter")


def test_build_metadata_has_new_and_legacy_scalar_fields():
    chunk = Chunk(
        text="hello world",
        heading="Background",
        level=2,
        section_path=["My Book", "Chapter 1: Intro", "Background"],
        page_start=2,
        page_end=3,
        token_count=2,
    )
    md = build_metadata(
        chunk, doc_id="d1", book_title="My Book",
        chapter_number=1, chapter_title="Intro", chunk_index=0,
    )
    for key in (
        "doc_id", "chunk_id", "section_path", "heading", "level", "page_start",
        "page_end", "token_count", "content_hash", "chunking_strategy",
        "chapter_number", "chapter_title", "page_number", "chunk_index",
        "book_title",
    ):
        assert key in md
    assert md["chunking_strategy"] == "fixed"  # Chunk default strategy
    assert md["page_number"] == md["page_start"] == 2
    assert md["section_path"] == "My Book > Chapter 1: Intro > Background"
    # Chroma requires scalar metadata values.
    assert all(isinstance(v, (str, int, float, bool)) for v in md.values())

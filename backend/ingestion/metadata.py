"""Per-chunk metadata builder (ARCHITECTURE.md Phase 1 item 12).

Produces the rich metadata the new pipeline stores in Chroma — doc_id,
chunk_id, section_path, heading/level, page span, token_count, content_hash —
while ALSO keeping the legacy fields (chapter_number, chapter_title,
page_number, chunk_index, book_title) the frontend and quiz pipeline rely on.
"""

from __future__ import annotations

import hashlib
import re
from typing import Any

from ingestion.chunking import Chunk
from ingestion.parsers.base import DocTree, Section, walk

_CHAPTER_RE = re.compile(r"(?:chapter|ch\.?)\s*(\d+)", re.IGNORECASE)
_CHAPTER_PREFIX = re.compile(r"^\s*(?:chapter|ch\.?)\s*\d+\s*[:.\-–—]?\s*", re.IGNORECASE)


def chunk_id(text: str) -> str:
    """sha1 of the first 200 characters (Phase 1 item 12)."""
    return hashlib.sha1(text[:200].encode("utf-8")).hexdigest()


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def section_path_str(path: list[str]) -> str:
    return " > ".join(p for p in path if p)


def _chapter_sections(tree: DocTree) -> list[Section]:
    """The sections that represent chapters.

    Docling nests level-1 headings (chapters) under a level-0 title, so chapters
    are the level-1 headings. If a document has none (e.g. plain text), fall back
    to the top-level sections.
    """
    level1 = [s for s, _ in walk(tree.sections) if s.level == 1 and s.heading]
    return level1 or list(tree.sections)


def build_chapters(tree: DocTree) -> list[dict[str, Any]]:
    """Build the meta['chapters'] list expected by the frontend/quiz pipeline."""
    chapters: list[dict[str, Any]] = []
    for idx, section in enumerate(_chapter_sections(tree), start=1):
        heading = section.heading or f"Section {idx}"
        m = _CHAPTER_RE.search(heading)
        number = int(m.group(1)) if m else idx
        title = _CHAPTER_PREFIX.sub("", heading).strip() or heading
        chapters.append(
            {"number": number, "title": title, "page_start": section.page_start}
        )
    return chapters


def chapter_lookup(tree: DocTree) -> dict[str, tuple[int, str]]:
    """Map each chapter heading -> (chapter_number, chapter_title)."""
    sections = _chapter_sections(tree)
    chapters = build_chapters(tree)
    return {
        s.heading: (c["number"], c["title"])
        for s, c in zip(sections, chapters, strict=True)
    }


def resolve_chapter(
    section_path: list[str], lookup: dict[str, tuple[int, str]]
) -> tuple[int, str]:
    """Find the chapter a chunk belongs to from its heading path."""
    for heading in reversed(section_path):
        if heading in lookup:
            return lookup[heading]
    return (0, "Front Matter")


def build_metadata(
    chunk: Chunk,
    doc_id: str,
    book_title: str,
    chapter_number: int,
    chapter_title: str,
    chunk_index: int,
) -> dict[str, Any]:
    """Assemble the full Chroma metadata dict (all values are scalar)."""
    return {
        # --- new Phase 1 metadata ---
        "doc_id": doc_id,
        "chunk_id": chunk_id(chunk.text),
        "section_path": section_path_str(chunk.section_path),
        "heading": chunk.heading,
        "level": int(chunk.level),
        "page_start": int(chunk.page_start),
        "page_end": int(chunk.page_end),
        "token_count": int(chunk.token_count),
        "content_hash": content_hash(chunk.text),
        "chunking_strategy": chunk.strategy,
        # --- backward-compatible fields (frontend + quiz pipeline) ---
        "book_title": book_title,
        "chapter_number": int(chapter_number),
        "chapter_title": chapter_title,
        "page_number": int(chunk.page_start),
        "chunk_index": chunk_index,
    }

"""Section-bounded token chunking (TEMPORARY — full semantic chunker is Phase 2).

Chunks WITHIN each section's text using tiktoken, target 512 tokens with 64
overlap, and NEVER across section boundaries (ARCHITECTURE.md Phase 1 item 11).
Because Docling sections are paragraphs/subsections rather than arbitrary pages,
this already beats the legacy page-local chunker.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import tiktoken

from ingestion.parsers.base import DocTree, walk

_ENC = tiktoken.get_encoding("cl100k_base")


@dataclass
class Chunk:
    text: str
    heading: str
    level: int
    section_path: list[str] = field(default_factory=list)
    page_start: int = 1
    page_end: int = 1
    token_count: int = 0


def chunk_doctree(
    tree: DocTree,
    target_tokens: int = 512,
    overlap: int = 64,
) -> list[Chunk]:
    """Split each section's text into overlapping token windows.

    Every non-empty section yields at least one chunk (short sections are not
    dropped), and no chunk ever spans two sections.
    """
    step = max(1, target_tokens - overlap)
    chunks: list[Chunk] = []
    for section, path in walk(tree.sections):
        text = section.text.strip()
        if not text:
            continue
        tokens = _ENC.encode(text)
        n = len(tokens)
        i = 0
        while i < n:
            window = tokens[i : i + target_tokens]
            # A pure-overlap tail is already covered by the previous window.
            if i > 0 and len(window) <= overlap:
                break
            body = _ENC.decode(window).strip()
            if body:
                chunks.append(
                    Chunk(
                        text=body,
                        heading=section.heading,
                        level=section.level,
                        section_path=path,
                        page_start=section.page_start,
                        page_end=section.page_end,
                        token_count=len(window),
                    )
                )
            if i + target_tokens >= n:
                break
            i += step
    return chunks

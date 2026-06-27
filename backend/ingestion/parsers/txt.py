"""Plain-text parser — the fallback when there is no structure to recover."""

from __future__ import annotations

from pathlib import Path

from ingestion.parsers.base import DocTree, Parser, Section


class TxtParser(Parser):
    """Read a .txt file into a single untitled section.

    Plain text has no headings or pages, so it becomes one section spanning a
    single nominal page. The chunker still splits the body into token windows.
    """

    name = "txt"

    def parse(self, path: str) -> DocTree:
        text = Path(path).read_text(encoding="utf-8", errors="ignore")
        section = Section(
            heading="",
            level=0,
            page_start=1,
            page_end=1,
            text=text.strip(),
        )
        return DocTree(sections=[section])

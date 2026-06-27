"""Normalized document tree + the Parser interface.

Every parser (Docling, txt, PyMuPDF fallback) returns the SAME `DocTree` so the
rest of the ingestion pipeline (cleaning, chunking, metadata) is parser-agnostic
(ARCHITECTURE.md §2 ingest verdict, Phase 1 best-practice note).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterator
from dataclasses import dataclass, field


@dataclass
class Section:
    """One heading-bounded region of a document.

    A section owns its own `text` and may have nested `children` (sub-headings).
    `page_start`/`page_end` give the page span for citations.
    """

    heading: str
    level: int
    page_start: int
    page_end: int
    text: str = ""
    children: list[Section] = field(default_factory=list)


@dataclass
class DocTree:
    """A parsed document as a forest of sections."""

    sections: list[Section] = field(default_factory=list)


def walk(
    sections: list[Section], _ancestors: list[str] | None = None
) -> Iterator[tuple[Section, list[str]]]:
    """Depth-first walk yielding (section, heading_path) for every section.

    `heading_path` is the list of non-empty ancestor headings including this
    section's own heading — used to build `section_path` metadata.
    """
    ancestors = _ancestors or []
    for section in sections:
        path = ancestors + [section.heading] if section.heading else ancestors
        yield section, path
        if section.children:
            yield from walk(section.children, path)


class Parser(ABC):
    """Abstract parser: bytes/file on disk -> normalized `DocTree`."""

    name: str = "base"

    @abstractmethod
    def parse(self, path: str) -> DocTree:
        """Parse the file at `path` into a `DocTree`."""
        raise NotImplementedError

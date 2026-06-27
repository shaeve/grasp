"""Cleaning pass over a parsed DocTree (ARCHITECTURE.md §6.1, Phase 1 item 10).

Operates on SECTION text (not raw pages) so document structure is preserved:
  - strip lines that repeat across many pages (running headers/footers),
  - collapse 3+ consecutive blank lines down to 2,
  - drop non-printable control characters.
"""

from __future__ import annotations

import re
from collections import Counter

from ingestion.parsers.base import DocTree, Section, walk

# Control chars except tab (\t) and newline (\n).
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_BLANKS = re.compile(r"\n{3,}")
_TRAILING_WS = re.compile(r"[ \t]+(?=\n)")

# A header/footer candidate is a short line; long lines are real content.
_MAX_HEADER_LEN = 80


def _strip_control_chars(text: str) -> str:
    return _CONTROL.sub("", text)


def _collapse_blank_lines(text: str) -> str:
    return _BLANKS.sub("\n\n", _TRAILING_WS.sub("", text))


def _all_lines(tree: DocTree) -> list[str]:
    lines: list[str] = []
    for section, _path in walk(tree.sections):
        lines.extend(line.strip() for line in section.text.splitlines())
    return [ln for ln in lines if ln]


def repeated_lines(
    tree: DocTree, page_count: int, threshold: float = 0.3
) -> set[str]:
    """Lines that recur on more than `threshold` of the pages (headers/footers).

    Requires a count of at least 3 so tiny documents (e.g. a one-page DOCX,
    where page_count is unreliable) are never over-stripped.
    """
    counts = Counter(_all_lines(tree))
    min_count = max(3, int(threshold * page_count))
    return {
        line
        for line, n in counts.items()
        if n >= min_count and len(line) <= _MAX_HEADER_LEN
    }


def _clean_text(text: str, drop: set[str]) -> str:
    text = _strip_control_chars(text)
    if drop:
        kept = [ln for ln in text.splitlines() if ln.strip() not in drop]
        text = "\n".join(kept)
    return _collapse_blank_lines(text).strip()


def clean_doctree(tree: DocTree, page_count: int | None = None) -> DocTree:
    """Clean every section's text in place and return the same tree."""
    if page_count is None:
        page_count = max((s.page_end for s, _ in walk(tree.sections)), default=1)
    drop = repeated_lines(tree, page_count)

    def _recurse(sections: list[Section]) -> None:
        for section in sections:
            section.text = _clean_text(section.text, drop)
            _recurse(section.children)

    _recurse(tree.sections)
    return tree

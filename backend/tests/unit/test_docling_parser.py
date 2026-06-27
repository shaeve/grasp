"""Unit test for the Docling parser (skipped if docling is not installed)."""

from pathlib import Path

import pytest

pytest.importorskip("docling")

from ingestion.parsers.base import walk  # noqa: E402
from ingestion.parsers.docling import DoclingParser  # noqa: E402

BOOK = (
    Path(__file__).resolve().parents[1]
    / "eval"
    / "datasets"
    / "sample_book"
    / "the_veltrine_handbook.docx"
)


def test_docling_parses_docx_hierarchy():
    if not BOOK.exists():
        pytest.skip("sample book missing")
    tree = DoclingParser().parse(str(BOOK))
    sections = [s for s, _ in walk(tree.sections)]
    headings = [s.heading for s in sections]

    # chapter (level 1) and a nested subsection are both recovered
    assert any("Chapter 1" in h for h in headings)
    assert "The Amber Current" in headings
    levels = {s.heading: s.level for s in sections}
    assert levels["Chapter 1: The Veltrine Sea"] == 1
    assert levels["The Amber Current"] == 2

    # leaf text is captured
    joined = " ".join(s.text for s in sections)
    assert "412 fathoms" in joined

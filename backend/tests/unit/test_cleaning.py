"""Unit tests for the DocTree cleaning pass."""

from ingestion.cleaning import (
    _collapse_blank_lines,
    _strip_control_chars,
    clean_doctree,
    repeated_lines,
)
from ingestion.parsers.base import DocTree, Section


def test_strip_control_chars_keeps_tabs_and_newlines():
    assert _strip_control_chars("a\x00b\x07c") == "abc"
    assert _strip_control_chars("keep\ttab\nnl") == "keep\ttab\nnl"


def test_collapse_blank_lines_and_trailing_space():
    assert _collapse_blank_lines("a\n\n\n\nb") == "a\n\nb"
    assert _collapse_blank_lines("a   \nb") == "a\nb"


def _doc_with_repeated_header() -> DocTree:
    secs = [
        Section(
            heading=f"Section {i}",
            level=1,
            page_start=i,
            page_end=i,
            text=f"ACME PRESS\nUnique body line {i}.",
        )
        for i in range(1, 11)
    ]
    return DocTree(sections=secs)


def test_repeated_lines_flags_running_header():
    tree = _doc_with_repeated_header()
    rep = repeated_lines(tree, page_count=10)
    assert "ACME PRESS" in rep
    assert "Unique body line 1." not in rep


def test_clean_doctree_strips_header_keeps_content():
    tree = _doc_with_repeated_header()
    clean_doctree(tree, page_count=10)
    assert "ACME PRESS" not in tree.sections[0].text
    assert "Unique body line 1." in tree.sections[0].text

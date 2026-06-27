"""Unit test for the PyMuPDF fallback parser (creates a tiny PDF with fitz)."""

import fitz

from ingestion.parsers.fallback import PyMuPDFParser


def test_pymupdf_parser_reads_text(tmp_path):
    pdf = tmp_path / "tiny.pdf"
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Hello fallback world")
    doc.save(str(pdf))
    doc.close()

    tree = PyMuPDFParser().parse(str(pdf))
    assert len(tree.sections) == 1
    section = tree.sections[0]
    assert "Hello fallback world" in section.text
    assert section.page_start == 1
    assert section.page_end == 1

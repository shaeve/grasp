"""PyMuPDF fallback parser — used when Docling fails on a PDF.

Builds a DocTree from the PDF's table of contents when present (one flat
section per TOC entry, with page spans), otherwise a single whole-document
section. Less structure than Docling, but robust.
"""

from __future__ import annotations

import fitz  # PyMuPDF

from ingestion.parsers.base import DocTree, Parser, Section


class PyMuPDFParser(Parser):
    name = "pymupdf"

    def parse(self, path: str) -> DocTree:
        doc = fitz.open(path)
        pages = [(i + 1, page.get_text("text")) for i, page in enumerate(doc)]
        toc = [(lvl, title.strip(), pg) for lvl, title, pg in (doc.get_toc() or [])]
        n_pages = len(pages)
        doc.close()

        toc = [entry for entry in toc if entry[1]]
        if not toc:
            full = "\n".join(text for _, text in pages)
            return DocTree(
                [Section(heading="", level=0, page_start=1, page_end=n_pages, text=full)]
            )

        sections: list[Section] = []
        for idx, (level, title, page) in enumerate(toc):
            start = page
            end = toc[idx + 1][2] - 1 if idx + 1 < len(toc) else n_pages
            end = max(end, start)
            body = "\n".join(text for p, text in pages if start <= p <= end)
            sections.append(
                Section(
                    heading=title,
                    level=level,
                    page_start=start,
                    page_end=end,
                    text=body,
                )
            )
        return DocTree(sections)

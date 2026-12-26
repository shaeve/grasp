"""Docling parser — the primary parser for PDF / DOCX / HTML / MD.

Converts a Docling document into the normalized `DocTree`, preserving heading
hierarchy and capturing page spans for every section (ARCHITECTURE.md Phase 1
item 9). OCR is enabled only when the parsed text density is low (a likely
scanned PDF), per the < 50 chars/page heuristic.
"""

from __future__ import annotations

from docling.datamodel.base_models import InputFormat
from docling.datamodel.pipeline_options import PdfPipelineOptions
from docling.document_converter import DocumentConverter, PdfFormatOption

from ingestion.parsers.base import DocTree, Parser, Section

_HEADING_LABELS = {"section_header", "title"}
_SKIP_LABELS = {"page_header", "page_footer", "picture", "table"}


def _label(item: object) -> str:
    label = getattr(item, "label", None)
    return getattr(label, "value", str(label or "")).lower()


def _page_of(item: object) -> int | None:
    prov = getattr(item, "prov", None) or []
    if prov:
        return getattr(prov[0], "page_no", None)
    return None


def _heading_level(item: object) -> int:
    lvl = getattr(item, "level", None)
    try:
        return int(lvl) if lvl is not None else 1
    except (TypeError, ValueError):
        return 1


class DoclingParser(Parser):
    name = "docling"

    def __init__(self, ocr_char_threshold: float = 50.0) -> None:
        self.ocr_char_threshold = ocr_char_threshold

    # -- conversion ----------------------------------------------------------
    def _converter(self, do_ocr: bool) -> DocumentConverter:
        pdf_opts = PdfPipelineOptions(do_ocr=do_ocr)
        return DocumentConverter(
            allowed_formats=[
                InputFormat.PDF,
                InputFormat.DOCX,
                InputFormat.PPTX,
                InputFormat.HTML,
                InputFormat.MD,
            ],
            format_options={
                InputFormat.PDF: PdfFormatOption(pipeline_options=pdf_opts)
            },
        )

    def parse(self, path: str) -> DocTree:
        doc = self._converter(do_ocr=False).convert(path).document
        if path.lower().endswith(".pdf"):
            pages = self._page_count(doc)
            chars = sum(len(getattr(it, "text", "") or "") for it, _ in doc.iterate_items())
            if pages > 0 and (chars / pages) < self.ocr_char_threshold:
                doc = self._converter(do_ocr=True).convert(path).document
        return self._to_doctree(doc)

    @staticmethod
    def _page_count(doc: object) -> int:
        pages = getattr(doc, "pages", None)
        if pages:
            try:
                return len(pages)
            except TypeError:
                pass
        max_page = 0
        for item, _ in doc.iterate_items():  # type: ignore[attr-defined]
            p = _page_of(item)
            if p:
                max_page = max(max_page, p)
        return max_page

    # -- tree building -------------------------------------------------------
    def _to_doctree(self, doc: object) -> DocTree:
        roots: list[Section] = []
        stack: list[Section] = []  # open sections, outermost first
        current: Section | None = None

        def _bump_pages(page: int | None) -> None:
            if page is None:
                return
            for section in stack:
                section.page_start = min(section.page_start, page) if section.page_start else page
                section.page_end = max(section.page_end, page)

        for item, _depth in doc.iterate_items():  # type: ignore[attr-defined]
            label = _label(item)
            if label in _SKIP_LABELS:
                continue
            text = (getattr(item, "text", "") or "").strip()
            page = _page_of(item)

            if label in _HEADING_LABELS:
                level = 0 if label == "title" else _heading_level(item)
                section = Section(
                    heading=text,
                    level=level,
                    page_start=page or 1,
                    page_end=page or 1,
                )
                while stack and stack[-1].level >= level:
                    stack.pop()
                if stack:
                    stack[-1].children.append(section)
                else:
                    roots.append(section)
                stack.append(section)
                current = section
                _bump_pages(page)
                continue

            if not text:
                continue
            if current is None:
                current = Section(heading="", level=0, page_start=page or 1, page_end=page or 1)
                roots.append(current)
                stack.append(current)
            current.text = f"{current.text}\n{text}".strip() if current.text else text
            current.page_end = max(current.page_end, page or current.page_end)
            _bump_pages(page)

        return DocTree(sections=roots)

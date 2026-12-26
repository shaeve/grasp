"""Map-reduce study-note generation.

Notes is a different job from the RAG chat: comprehensive **synthesis** of a
whole book, reworded (not quoted), with no topic dropped and no citation chips.

- MAP: one LLM call per chapter turns that chapter's *full* chunks into a clean
  Markdown section. (Not retrieval — the caller passes every chunk of the
  chapter so nothing is left out.)
- REDUCE: one call over the section headings produces a one-line hook and a
  de-duplicated Key Terms glossary.

All model calls go through `generation.llm.complete` (the provider choke-point).
The assembled envelope's structured `sections` + `key_terms` are the substrate
flashcards and mindmap reuse later.
"""
from __future__ import annotations

import json
import re
import time
from typing import Any, Callable

from generation.llm import complete
from monitoring.logging import get_logger

log = get_logger("notes")


def _strip_fences(text: str) -> str:
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    return text.strip()


def _safe_json_load(text: str) -> Any:
    if not text:
        return None
    cleaned = _strip_fences(text)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass
    for pattern in (r"(\{.*\})", r"(\[.*\])"):
        m = re.search(pattern, cleaned, re.DOTALL)
        if m:
            try:
                return json.loads(m.group(1))
            except json.JSONDecodeError:
                continue
    return None


class NotesEngine:
    def _format_chunks(self, chunks: list[dict], max_chars: int = 8000) -> str:
        """Join every chunk's text, hard-capped so a huge chapter never
        overflows the model's context. Truncates the tail rather than dropping
        whole chunks silently."""
        joined = "\n\n".join(c.get("text", "") for c in chunks)
        return joined[:max_chars]

    def _first_heading(self, markdown: str) -> str:
        for line in markdown.splitlines():
            s = line.strip()
            if s.startswith("## "):
                return s[3:].strip()
        return ""

    def generate_section(
        self, book_title: str, chapter: int, chapter_title: str, chunks: list[dict]
    ) -> str:
        """MAP: a clean Markdown study-note section for one chapter."""
        source = self._format_chunks(chunks)
        prompt = (
            f'Rewrite Chapter {chapter} ("{chapter_title}") of "{book_title}" into '
            "clean, comprehensive study notes in Markdown.\n\n"
            "Rules:\n"
            "- Cover EVERY point in the SOURCE below. Leave no topic out.\n"
            "- Reword in clear note-language; do NOT copy sentences verbatim.\n"
            "- Do NOT use em dashes (the long dash). Use commas, colons, or periods.\n"
            "- Begin with a '## ' heading naming this chapter's topic.\n"
            "- Use concise bullet points; **bold** the key term in each.\n"
            "- Keep any code blocks or tables from the source intact.\n"
            "- Never write 'the text does not cover' or similar. Just synthesize "
            "what IS here.\n\n"
            f"SOURCE:\n{source}\n\n"
            "Markdown notes:"
        )
        return complete(
            [{"role": "user", "content": prompt}], temperature=0.3, max_tokens=1500
        )

    def synthesize(
        self, book_title: str, sections: list[dict]
    ) -> tuple[str, list[dict]]:
        """REDUCE: a one-line hook + de-duplicated Key Terms glossary.

        On malformed/empty JSON, returns ("", []) rather than failing the note.
        """
        outline = "\n".join(
            f"- {s['heading']}: {s['markdown'][:200]}" for s in sections
        )
        prompt = (
            f'These are study-note sections for "{book_title}":\n\n{outline}\n\n'
            "Return ONLY valid JSON (no markdown fences, no prose) of the form:\n"
            '{"hook": "<one engaging line introducing the whole note>", '
            '"key_terms": [{"term": "...", "definition": "..."}]}\n'
            "key_terms collects the most important cross-cutting terms (deduplicated). JSON:"
        )
        raw = complete(
            [{"role": "user", "content": prompt}], temperature=0.2, max_tokens=800
        )
        data = _safe_json_load(raw)
        if not isinstance(data, dict):
            return "", []
        hook = data.get("hook") or ""
        raw_terms = data.get("key_terms")
        key_terms = (
            [t for t in raw_terms if isinstance(t, dict) and t.get("term")]
            if isinstance(raw_terms, list)
            else []
        )
        return hook, key_terms

    def generate_notes(
        self, book: dict, chunk_fetcher: Callable[[int], list[dict]]
    ) -> dict:
        """Orchestrate map-reduce over the book's chapters into a notes envelope.

        Skips chapters with no chunks. A single chapter's failure is recorded in
        `warnings` and the rest proceed; only an all-chapters-failed book raises.
        """
        book_id = book.get("book_id")
        title = (book.get("book_summary") or {}).get("title", "Untitled")
        chapters = book.get("chapters") or []

        sections: list[dict] = []
        warnings: list[str] = []
        source_chapters: list[int] = []

        for ch in chapters:
            num = ch.get("number")
            ch_title = ch.get("title") or f"Chapter {num}"
            chunks = chunk_fetcher(num)
            if not chunks:
                continue
            try:
                markdown = self.generate_section(title, num, ch_title, chunks)
            except Exception as e:  # noqa: BLE001 - one bad chapter must not sink the note
                log.info("notes.section_failed", chapter=num, error=str(e))
                warnings.append(f"Chapter {num} could not be generated.")
                continue
            sections.append(
                {
                    "chapter": num,
                    "heading": self._first_heading(markdown) or ch_title,
                    "markdown": markdown,
                }
            )
            source_chapters.append(num)

        if not sections:
            raise RuntimeError(
                "Notes generation failed: no chapter produced content."
            )

        try:
            hook, key_terms = self.synthesize(title, sections)
        except Exception as e:  # noqa: BLE001 - a reduce failure must not discard finished sections
            log.info("notes.reduce_failed", error=str(e))
            hook, key_terms = "", []
            warnings.append("Summary and glossary could not be generated.")
        return {
            "book_id": book_id,
            "title": title,
            "hook": hook,
            "sections": sections,
            "key_terms": key_terms,
            "source_chapters": source_chapters,
            "warnings": warnings,
            "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }

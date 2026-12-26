"""Per-chapter flashcard generation.

A different job from Notes (a synthesized doc) and Quiz (graded questions):
quick recall cards — a front (term or short question) and a back (the reworded
answer). One `complete()` call over a chapter's chunks returns a JSON array of
cards; bad or empty model output degrades to an empty deck rather than raising,
so the endpoint never 500s on a flaky generation.

All model calls go through `generation.llm.complete` (the provider choke-point).
"""
from __future__ import annotations

import json
import re
from typing import Any, Callable

from generation.llm import complete
from monitoring.logging import get_logger

log = get_logger("flashcards")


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
    m = re.search(r"(\[.*\])", cleaned, re.DOTALL)
    if m:
        try:
            return json.loads(m.group(1))
        except json.JSONDecodeError:
            return None
    return None


class FlashcardsEngine:
    def __init__(self, completion: Callable[..., str] = complete) -> None:
        self._complete = completion

    def _format_chunks(self, chunks: list[dict], max_chars: int = 8000) -> str:
        joined = "\n\n".join(c.get("text", "") for c in chunks)
        return joined[:max_chars]

    def generate(
        self,
        book_title: str,
        chapter: int,
        chapter_title: str,
        chunks: list[dict],
        count: int = 12,
    ) -> list[dict]:
        """Return up to `count` {front, back} cards for one chapter.

        Degrades to [] (never raises) on empty input, a model error, or
        unparseable output.
        """
        source = self._format_chunks(chunks)
        if not source.strip():
            return []
        prompt = (
            f'Make up to {count} study flashcards from Chapter {chapter} '
            f'("{chapter_title}") of "{book_title}".\n\n'
            "Each card has a FRONT (a key term or a short recall question) and a "
            "BACK (the answer/definition, reworded in your own words, not copied).\n"
            "Rules:\n"
            "- Cover the most important, testable points; no trivia.\n"
            "- Keep each side concise. Do NOT use em dashes.\n"
            "- Return ONLY a JSON array, no prose before or after. Example:\n"
            '[{"front":"term or question","back":"the answer"}]\n\n'
            f"SOURCE:\n{source}\n\nJSON array:"
        )
        try:
            raw = self._complete(
                [{"role": "user", "content": prompt}],
                temperature=0.3,
                max_tokens=1500,
            )
        except Exception as exc:  # noqa: BLE001 - a flaky generation must not 500
            log.info("flashcards.generate_failed", chapter=chapter, error=str(exc))
            return []
        data = _safe_json_load(raw)
        if not isinstance(data, list):
            log.info("flashcards.unparseable", chapter=chapter)
            return []
        cards: list[dict] = []
        for item in data:
            if not isinstance(item, dict):
                continue
            front = str(item.get("front", "")).strip()
            back = str(item.get("back", "")).strip()
            if front and back:
                cards.append({"front": front, "back": back})
        return cards[:count]

"""On-demand concept-map generation for a whole source.

Map-reduce like Notes, but the product is a graph, not prose:
- MAP: per chapter, extract a few key concepts (chapter-tagged nodes).
- REDUCE: one call over all concepts returns the relationships (edges).

Degrades gracefully: a failed connect step still returns the nodes (an unlinked
map), and no concepts returns an empty graph. Never raises. All model calls go
through `generation.llm.complete` (the provider choke-point).
"""
from __future__ import annotations

import json
import re
from typing import Any, Callable

from generation.llm import complete
from monitoring.logging import get_logger

log = get_logger("mindmap")

_MAX_NODES = 24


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


def _slug(label: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-")


class MindmapEngine:
    def __init__(self, completion: Callable[..., str] = complete) -> None:
        self._complete = completion

    def _format_chunks(self, chunks: list[dict], max_chars: int = 7000) -> str:
        joined = "\n\n".join(c.get("text", "") for c in chunks)
        return joined[:max_chars]

    def extract_concepts(
        self,
        book_title: str,
        chapter: int,
        chapter_title: str,
        chunks: list[dict],
        k: int = 4,
    ) -> list[dict]:
        source = self._format_chunks(chunks)
        if not source.strip():
            return []
        prompt = (
            f'List the {k} most important concepts in Chapter {chapter} '
            f'("{chapter_title}") of "{book_title}".\n'
            "A concept is a short noun phrase (2-4 words). Do NOT use em dashes.\n"
            'Return ONLY a JSON array, e.g. [{"label":"gradient descent"}]\n\n'
            f"SOURCE:\n{source}\n\nJSON array:"
        )
        try:
            # Budget generously: reasoning models (e.g. gpt-oss) spend tokens on
            # hidden reasoning before any content, so a tight cap returns an empty
            # string and the chapter silently contributes no concepts.
            raw = self._complete(
                [{"role": "user", "content": prompt}], temperature=0.2, max_tokens=1200
            )
        except Exception as exc:  # noqa: BLE001
            log.info("mindmap.extract_failed", chapter=chapter, error=str(exc))
            return []
        data = _safe_json_load(raw)
        if not isinstance(data, list):
            return []
        out: list[dict] = []
        seen: set[str] = set()
        for item in data:
            if not isinstance(item, dict):
                continue
            label = str(item.get("label", "")).strip()
            cid = _slug(label)
            if not label or not cid or cid in seen:
                continue
            seen.add(cid)
            out.append({"id": cid, "label": label, "chapter": chapter})
            if len(out) >= k:
                break
        return out

    def connect(self, book_title: str, concepts: list[dict]) -> list[dict]:
        if len(concepts) < 2:
            return []
        ids = {c["id"] for c in concepts}
        listing = "\n".join(f'{c["id"]}: {c["label"]}' for c in concepts)
        prompt = (
            f'These are key concepts from "{book_title}". List the important '
            "relationships between them as directed edges.\n"
            "Use ONLY the given ids. Each edge has a short label (1-3 words, no em "
            'dashes). Return ONLY a JSON array, e.g. '
            '[{"source":"id1","target":"id2","label":"causes"}]\n\n'
            f"CONCEPTS:\n{listing}\n\nJSON array:"
        )
        try:
            # Connecting ~24 concepts is a heavy reasoning task; a tight token cap
            # lets the model's hidden reasoning consume the whole budget and return
            # empty content, yielding a map with no edges. Budget for it.
            raw = self._complete(
                [{"role": "user", "content": prompt}], temperature=0.2, max_tokens=2500
            )
        except Exception as exc:  # noqa: BLE001
            log.info("mindmap.connect_failed", error=str(exc))
            raise
        data = _safe_json_load(raw)
        if not isinstance(data, list):
            return []
        edges: list[dict] = []
        for item in data:
            if not isinstance(item, dict):
                continue
            src = str(item.get("source", "")).strip()
            tgt = str(item.get("target", "")).strip()
            if src in ids and tgt in ids and src != tgt:
                edges.append(
                    {"source": src, "target": tgt, "label": str(item.get("label", "")).strip()}
                )
        return edges

    def generate(self, book: dict, get_chapter_chunks: Callable[[int], list[dict]]) -> dict:
        book_title = book.get("book_summary", {}).get("title", "")
        nodes: list[dict] = []
        seen: set[str] = set()
        chapters_present: list[int] = []
        for ch in book.get("chapters", []):
            number = ch.get("number")
            concepts = self.extract_concepts(
                book_title, number, ch.get("title", ""), get_chapter_chunks(number)
            )
            for c in concepts:
                if c["id"] in seen or len(nodes) >= _MAX_NODES:
                    continue
                seen.add(c["id"])
                nodes.append(c)
            if concepts and number not in chapters_present:
                chapters_present.append(number)

        warnings: list[str] = []
        edges: list[dict] = []
        if len(nodes) >= 2:
            try:
                edges = self.connect(book_title, nodes)
            except Exception:
                warnings.append("Connections could not be generated; showing concepts only.")
                edges = []

        return {
            "nodes": nodes,
            "edges": edges,
            "source_chapters": sorted(chapters_present),
            "warnings": warnings,
        }

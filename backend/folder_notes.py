"""Assemble one folder study document from per-source notes.

Pure assembler: `make_book_notes(book)` produces a single book's notes envelope
(in `main` this is `NotesEngine.generate_notes`). A source that yields no
sections is skipped with a warning rather than crashing the folder doc. v1
organizes by source; cross-source (by-topic) synthesis is a later iteration.
"""
from __future__ import annotations

from typing import Any, Callable


def build_folder_notes(
    folder_name: str,
    books: list[dict[str, Any]],
    make_book_notes: Callable[[dict], dict],
) -> dict[str, Any]:
    """Return {name, sources:[{book_id,title,hook,sections,key_terms}], warnings}."""
    sources: list[dict[str, Any]] = []
    warnings: list[str] = []
    for book in books:
        title = (book.get("book_summary") or {}).get("title", "Untitled")
        try:
            env = make_book_notes(book)
        except Exception:
            # A source whose note generation fails entirely (e.g. every chapter
            # failed) is skipped with a warning — one bad source never sinks the
            # whole folder doc.
            warnings.append(f"No notes could be generated for {title}.")
            continue
        if env.get("sections"):
            sources.append(
                {
                    "book_id": book.get("book_id"),
                    "title": title,
                    "hook": env.get("hook", ""),
                    "sections": env.get("sections", []),
                    "key_terms": env.get("key_terms", []),
                }
            )
        else:
            warnings.append(f"No notes could be generated for {title}.")
    return {"name": folder_name, "sources": sources, "warnings": warnings}

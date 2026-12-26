"""SQLite-backed persistence for chat sessions and quizzes.

ARCHITECTURE.md §3 item 4: the old `SESSIONS` and `QUIZZES` dicts in `main.py`
were process-local — lost on reload and unsafe under multi-worker uvicorn.
This is a thin, stdlib-only (`sqlite3`, no ORM) replacement with the same
get/put shape, so endpoints keep their in-process speed but state now survives
reloads and is shared across worker processes via the SQLite file.

A fresh connection is opened per call (cheap) so the store is safe to use from
FastAPI's threadpool and from multiple worker processes. WAL mode keeps
concurrent readers/writers from blocking each other.
"""

from __future__ import annotations

import json
import os
import sqlite3
import time
from contextlib import closing
from pathlib import Path
from typing import Any

DEFAULT_DB_PATH = Path(
    os.getenv(
        "STATE_DB_PATH",
        str(Path(os.getenv("CHROMA_PERSIST_DIR", "./chroma_data")) / "app_state.sqlite3"),
    )
)


class SQLiteStore:
    """Persist chat session histories and generated quizzes in SQLite."""

    def __init__(self, db_path: str | os.PathLike[str] | None = None) -> None:
        self.db_path = Path(db_path) if db_path is not None else DEFAULT_DB_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=30)
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=5000")
        return conn

    def _init_db(self) -> None:
        with closing(self._connect()) as conn, conn:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS sessions ("
                "  session_id TEXT PRIMARY KEY,"
                "  history    TEXT NOT NULL,"
                "  updated_at REAL NOT NULL)"
            )
            conn.execute(
                "CREATE TABLE IF NOT EXISTS quizzes ("
                "  quiz_id    TEXT PRIMARY KEY,"
                "  payload    TEXT NOT NULL,"
                "  created_at REAL NOT NULL)"
            )
            conn.execute(
                "CREATE TABLE IF NOT EXISTS notes ("
                "  book_id    TEXT PRIMARY KEY,"
                "  payload    TEXT NOT NULL,"
                "  created_at REAL NOT NULL)"
            )
            conn.execute(
                "CREATE TABLE IF NOT EXISTS flashcards ("
                "  book_id    TEXT NOT NULL,"
                "  chapter    INTEGER NOT NULL,"
                "  payload    TEXT NOT NULL,"
                "  created_at REAL NOT NULL,"
                "  PRIMARY KEY (book_id, chapter))"
            )
            conn.execute(
                "CREATE TABLE IF NOT EXISTS mindmap ("
                "  book_id    TEXT PRIMARY KEY,"
                "  payload    TEXT NOT NULL,"
                "  created_at REAL NOT NULL)"
            )

    # ---- sessions ----------------------------------------------------------
    def get_session(self, session_id: str) -> list[dict[str, Any]]:
        """Return the stored history for `session_id`, or [] if absent."""
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT history FROM sessions WHERE session_id = ?", (session_id,)
            ).fetchone()
        return json.loads(row[0]) if row else []

    def put_session(self, session_id: str, history: list[dict[str, Any]]) -> None:
        payload = json.dumps(history, default=str)
        with closing(self._connect()) as conn, conn:
            conn.execute(
                "INSERT INTO sessions (session_id, history, updated_at) VALUES (?, ?, ?) "
                "ON CONFLICT(session_id) DO UPDATE SET "
                "history = excluded.history, updated_at = excluded.updated_at",
                (session_id, payload, time.time()),
            )

    # ---- quizzes -----------------------------------------------------------
    def get_quiz(self, quiz_id: str) -> dict[str, Any] | None:
        """Return the stored quiz payload for `quiz_id`, or None if absent."""
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT payload FROM quizzes WHERE quiz_id = ?", (quiz_id,)
            ).fetchone()
        return json.loads(row[0]) if row else None

    def put_quiz(self, quiz_id: str, payload: dict[str, Any]) -> None:
        data = json.dumps(payload, default=str)
        with closing(self._connect()) as conn, conn:
            conn.execute(
                "INSERT INTO quizzes (quiz_id, payload, created_at) VALUES (?, ?, ?) "
                "ON CONFLICT(quiz_id) DO UPDATE SET "
                "payload = excluded.payload, created_at = excluded.created_at",
                (quiz_id, data, time.time()),
            )

    # ---- notes -------------------------------------------------------------
    def get_notes(self, book_id: str) -> dict[str, Any] | None:
        """Return the stored notes payload for `book_id`, or None if absent."""
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT payload FROM notes WHERE book_id = ?", (book_id,)
            ).fetchone()
        return json.loads(row[0]) if row else None

    def put_notes(self, book_id: str, payload: dict[str, Any]) -> None:
        data = json.dumps(payload, default=str)
        with closing(self._connect()) as conn, conn:
            conn.execute(
                "INSERT INTO notes (book_id, payload, created_at) VALUES (?, ?, ?) "
                "ON CONFLICT(book_id) DO UPDATE SET "
                "payload = excluded.payload, created_at = excluded.created_at",
                (book_id, data, time.time()),
            )

    def delete_notes(self, book_id: str) -> None:
        """Remove the stored notes for `book_id` (no-op if absent)."""
        with closing(self._connect()) as conn, conn:
            conn.execute("DELETE FROM notes WHERE book_id = ?", (book_id,))

    # ---- flashcards --------------------------------------------------------
    def get_flashcards(self, book_id: str, chapter: int) -> list[Any] | None:
        """Return the stored card list for a (book, chapter), or None if absent."""
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT payload FROM flashcards WHERE book_id = ? AND chapter = ?",
                (book_id, chapter),
            ).fetchone()
        return json.loads(row[0]) if row else None

    def put_flashcards(
        self, book_id: str, chapter: int, cards: list[Any]
    ) -> None:
        data = json.dumps(cards, default=str)
        with closing(self._connect()) as conn, conn:
            conn.execute(
                "INSERT INTO flashcards (book_id, chapter, payload, created_at) "
                "VALUES (?, ?, ?, ?) "
                "ON CONFLICT(book_id, chapter) DO UPDATE SET "
                "payload = excluded.payload, created_at = excluded.created_at",
                (book_id, chapter, data, time.time()),
            )

    def delete_flashcards_for_book(self, book_id: str) -> int:
        """Delete every chapter deck for `book_id`; return the number removed."""
        with closing(self._connect()) as conn, conn:
            cur = conn.execute(
                "DELETE FROM flashcards WHERE book_id = ?", (book_id,)
            )
            return cur.rowcount

    # ---- mindmap -----------------------------------------------------------
    def get_mindmap(self, book_id: str) -> dict[str, Any] | None:
        """Return the stored mindmap graph for `book_id`, or None if absent."""
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT payload FROM mindmap WHERE book_id = ?", (book_id,)
            ).fetchone()
        return json.loads(row[0]) if row else None

    def put_mindmap(self, book_id: str, graph: dict[str, Any]) -> None:
        data = json.dumps(graph, default=str)
        with closing(self._connect()) as conn, conn:
            conn.execute(
                "INSERT INTO mindmap (book_id, payload, created_at) VALUES (?, ?, ?) "
                "ON CONFLICT(book_id) DO UPDATE SET "
                "payload = excluded.payload, created_at = excluded.created_at",
                (book_id, data, time.time()),
            )

    def delete_mindmap_for_book(self, book_id: str) -> int:
        """Delete the mindmap for `book_id`; return the number removed."""
        with closing(self._connect()) as conn, conn:
            cur = conn.execute("DELETE FROM mindmap WHERE book_id = ?", (book_id,))
            return cur.rowcount

    def delete_quizzes_for_book(self, book_id: str) -> int:
        """Delete every quiz whose payload belongs to `book_id`; return the count.

        Quizzes are keyed by quiz_id, so the book is read out of each payload.
        """
        with closing(self._connect()) as conn, conn:
            rows = conn.execute("SELECT quiz_id, payload FROM quizzes").fetchall()
            doomed = [
                qid
                for qid, payload in rows
                if json.loads(payload).get("book_id") == book_id
            ]
            conn.executemany(
                "DELETE FROM quizzes WHERE quiz_id = ?", [(q,) for q in doomed]
            )
        return len(doomed)

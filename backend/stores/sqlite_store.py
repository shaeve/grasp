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
import uuid
from contextlib import closing
from pathlib import Path
from typing import Any

DEFAULT_DB_PATH = Path(
    os.getenv(
        "STATE_DB_PATH",
        str(Path(os.getenv("CHROMA_PERSIST_DIR", "./chroma_data")) / "app_state.sqlite3"),
    )
)


def _percentile(values: list[float], p: float) -> float:
    """Nearest-rank percentile; 0.0 for empty. p in [0, 100]."""
    if not values:
        return 0.0
    import math

    s = sorted(values)
    rank = max(1, min(len(s), math.ceil(p / 100 * len(s))))
    return float(s[rank - 1])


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
            conn.execute(
                "CREATE TABLE IF NOT EXISTS folders ("
                "  id         TEXT PRIMARY KEY,"
                "  name       TEXT NOT NULL,"
                "  created_at REAL NOT NULL)"
            )
            conn.execute(
                "CREATE TABLE IF NOT EXISTS folder_members ("
                "  folder_id  TEXT NOT NULL,"
                "  book_id    TEXT NOT NULL,"
                "  PRIMARY KEY (folder_id, book_id))"
            )
            conn.execute(
                "CREATE TABLE IF NOT EXISTS folder_notes ("
                "  folder_id  TEXT PRIMARY KEY,"
                "  payload    TEXT NOT NULL,"
                "  created_at REAL NOT NULL)"
            )
            conn.execute(
                "CREATE TABLE IF NOT EXISTS llm_settings ("
                "  id         INTEGER PRIMARY KEY CHECK (id = 1),"
                "  provider   TEXT NOT NULL,"
                "  model      TEXT NOT NULL,"
                "  api_key    TEXT NOT NULL DEFAULT '',"
                "  base_url   TEXT,"
                "  updated_at REAL NOT NULL)"
            )
            # Observability (#7): one text-free row per LLM / retrieval call.
            # Stores counts and metadata only, never prompt/response content.
            conn.execute(
                "CREATE TABLE IF NOT EXISTS events ("
                "  id                INTEGER PRIMARY KEY AUTOINCREMENT,"
                "  ts                TEXT,"
                "  request_id        TEXT,"
                "  kind              TEXT,"
                "  feature           TEXT,"
                "  provider          TEXT,"
                "  model             TEXT,"
                "  latency_ms        INTEGER,"
                "  prompt_tokens     INTEGER,"
                "  completion_tokens INTEGER,"
                "  cost_usd          REAL,"
                "  status            TEXT,"
                "  error             TEXT,"
                "  extra             TEXT)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_events_ts ON events(ts)"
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

    # ---- folders -----------------------------------------------------------
    def create_folder(self, name: str) -> dict[str, Any]:
        """Create a folder and return {id, name, created_at}."""
        fid = uuid.uuid4().hex[:12]
        now = time.time()
        with closing(self._connect()) as conn, conn:
            conn.execute(
                "INSERT INTO folders (id, name, created_at) VALUES (?, ?, ?)",
                (fid, name, now),
            )
        return {"id": fid, "name": name, "created_at": now}

    def _folder_book_ids(self, conn: sqlite3.Connection, folder_id: str) -> list[str]:
        rows = conn.execute(
            "SELECT book_id FROM folder_members WHERE folder_id = ? ORDER BY rowid",
            (folder_id,),
        ).fetchall()
        return [r[0] for r in rows]

    def folder_book_ids(self, folder_id: str) -> list[str]:
        """Return the member book ids of a folder (empty if none/unknown)."""
        with closing(self._connect()) as conn:
            return self._folder_book_ids(conn, folder_id)

    def list_folders(self) -> list[dict[str, Any]]:
        """Return all folders (oldest first), each with its member book_ids."""
        with closing(self._connect()) as conn:
            rows = conn.execute(
                "SELECT id, name, created_at FROM folders ORDER BY created_at"
            ).fetchall()
            return [
                {
                    "id": r[0],
                    "name": r[1],
                    "created_at": r[2],
                    "book_ids": self._folder_book_ids(conn, r[0]),
                }
                for r in rows
            ]

    def get_folder(self, folder_id: str) -> dict[str, Any] | None:
        """Return {id, name, created_at, book_ids} or None if unknown."""
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT id, name, created_at FROM folders WHERE id = ?", (folder_id,)
            ).fetchone()
            if row is None:
                return None
            return {
                "id": row[0],
                "name": row[1],
                "created_at": row[2],
                "book_ids": self._folder_book_ids(conn, folder_id),
            }

    def add_folder_member(self, folder_id: str, book_id: str) -> None:
        """Add a source to a folder; adding the same source twice is a no-op."""
        with closing(self._connect()) as conn, conn:
            conn.execute(
                "INSERT OR IGNORE INTO folder_members (folder_id, book_id) VALUES (?, ?)",
                (folder_id, book_id),
            )

    def remove_folder_member(self, folder_id: str, book_id: str) -> None:
        with closing(self._connect()) as conn, conn:
            conn.execute(
                "DELETE FROM folder_members WHERE folder_id = ? AND book_id = ?",
                (folder_id, book_id),
            )

    def remove_book_from_all_folders(self, book_id: str) -> None:
        """Drop a source from every folder (called when the source is deleted)."""
        with closing(self._connect()) as conn, conn:
            conn.execute("DELETE FROM folder_members WHERE book_id = ?", (book_id,))

    def delete_folder(self, folder_id: str) -> None:
        """Delete a folder plus its membership and folder-notes (sources untouched)."""
        with closing(self._connect()) as conn, conn:
            conn.execute("DELETE FROM folders WHERE id = ?", (folder_id,))
            conn.execute("DELETE FROM folder_members WHERE folder_id = ?", (folder_id,))
            conn.execute("DELETE FROM folder_notes WHERE folder_id = ?", (folder_id,))

    def get_folder_notes(self, folder_id: str) -> dict[str, Any] | None:
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT payload FROM folder_notes WHERE folder_id = ?", (folder_id,)
            ).fetchone()
        return json.loads(row[0]) if row else None

    def put_folder_notes(self, folder_id: str, payload: dict[str, Any]) -> None:
        data = json.dumps(payload, default=str)
        with closing(self._connect()) as conn, conn:
            conn.execute(
                "INSERT INTO folder_notes (folder_id, payload, created_at) VALUES (?, ?, ?) "
                "ON CONFLICT(folder_id) DO UPDATE SET "
                "payload = excluded.payload, created_at = excluded.created_at",
                (folder_id, data, time.time()),
            )

    # ---- LLM settings (single row) -----------------------------------------
    def get_llm_settings(self) -> dict[str, Any] | None:
        """Return the stored LLM provider config, or None if never set."""
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT provider, model, api_key, base_url FROM llm_settings WHERE id = 1"
            ).fetchone()
        if row is None:
            return None
        return {
            "provider": row[0],
            "model": row[1],
            "api_key": row[2],
            "base_url": row[3],
        }

    def put_llm_settings(
        self, provider: str, model: str, api_key: str, base_url: str | None
    ) -> None:
        """Upsert the single LLM settings row."""
        with closing(self._connect()) as conn, conn:
            conn.execute(
                "INSERT INTO llm_settings (id, provider, model, api_key, base_url, updated_at) "
                "VALUES (1, ?, ?, ?, ?, ?) "
                "ON CONFLICT(id) DO UPDATE SET "
                "provider = excluded.provider, model = excluded.model, "
                "api_key = excluded.api_key, base_url = excluded.base_url, "
                "updated_at = excluded.updated_at",
                (provider, model, api_key, base_url, time.time()),
            )

    # ---- observability events ----------------------------------------------
    _EVENT_COLS = (
        "ts", "request_id", "kind", "feature", "provider", "model",
        "latency_ms", "prompt_tokens", "completion_tokens", "cost_usd",
        "status", "error", "extra",
    )

    def add_event(self, event: dict[str, Any]) -> None:
        """Persist one observability event. `extra` is JSON-encoded."""
        values = []
        for col in self._EVENT_COLS:
            if col == "extra":
                values.append(json.dumps(event.get("extra") or {}, default=str))
            else:
                values.append(event.get(col))
        placeholders = ", ".join("?" for _ in self._EVENT_COLS)
        cols = ", ".join(self._EVENT_COLS)
        with closing(self._connect()) as conn, conn:
            conn.execute(
                f"INSERT INTO events ({cols}) VALUES ({placeholders})", values
            )

    def list_events(self, limit: int = 100) -> list[dict[str, Any]]:
        """Return the most recent events (newest first), `extra` decoded."""
        cols = ", ".join(self._EVENT_COLS)
        with closing(self._connect()) as conn:
            rows = conn.execute(
                f"SELECT {cols} FROM events ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        out: list[dict[str, Any]] = []
        for row in rows:
            rec = dict(zip(self._EVENT_COLS, row))
            try:
                rec["extra"] = json.loads(rec["extra"]) if rec["extra"] else {}
            except (ValueError, TypeError):
                rec["extra"] = {}
            out.append(rec)
        return out

    def get_event_summary(self) -> dict[str, Any]:
        """Aggregate rollups over all events (percentiles computed in Python)."""
        with closing(self._connect()) as conn:
            rows = conn.execute(
                "SELECT kind, feature, latency_ms, prompt_tokens, completion_tokens, "
                "cost_usd, status, ts FROM events"
            ).fetchall()

        total = len(rows)
        empty = {
            "total": 0,
            "by_kind": {},
            "ok": 0,
            "errors": 0,
            "error_rate": 0.0,
            "by_feature": [],
            "latency_ms": {},
            "tokens": {"prompt": 0, "completion": 0, "total": 0},
            "cost_usd": 0.0,
            "span": {"first": None, "last": None},
        }
        if total == 0:
            return empty

        by_kind: dict[str, int] = {}
        ok = errors = 0
        prompt_sum = completion_sum = 0
        cost_sum = 0.0
        lat_by_kind: dict[str, list[float]] = {}
        feat_latencies: dict[str, list[float]] = {}
        feat_counts: dict[str, int] = {}
        feat_errors: dict[str, int] = {}
        timestamps: list[str] = []

        for kind, feature, latency_ms, pt, ct, cost, status, ts in rows:
            by_kind[kind] = by_kind.get(kind, 0) + 1
            if status == "error":
                errors += 1
            else:
                ok += 1
            prompt_sum += pt or 0
            completion_sum += ct or 0
            cost_sum += cost or 0.0
            lat = float(latency_ms or 0)
            lat_by_kind.setdefault(kind, []).append(lat)
            feat_latencies.setdefault(feature, []).append(lat)
            feat_counts[feature] = feat_counts.get(feature, 0) + 1
            if status == "error":
                feat_errors[feature] = feat_errors.get(feature, 0) + 1
            if ts:
                timestamps.append(ts)

        latency_ms = {
            kind: {"p50": _percentile(v, 50), "p95": _percentile(v, 95)}
            for kind, v in lat_by_kind.items()
        }
        by_feature = [
            {
                "feature": feat,
                "count": feat_counts[feat],
                "errors": feat_errors.get(feat, 0),
                "p50_ms": _percentile(feat_latencies[feat], 50),
                "p95_ms": _percentile(feat_latencies[feat], 95),
            }
            for feat in sorted(feat_counts, key=lambda f: feat_counts[f], reverse=True)
        ]
        timestamps.sort()
        return {
            "total": total,
            "by_kind": by_kind,
            "ok": ok,
            "errors": errors,
            "error_rate": round(errors / total, 4),
            "by_feature": by_feature,
            "latency_ms": latency_ms,
            "tokens": {
                "prompt": prompt_sum,
                "completion": completion_sum,
                "total": prompt_sum + completion_sum,
            },
            "cost_usd": round(cost_sum, 6),
            "span": {"first": timestamps[0], "last": timestamps[-1]},
        }

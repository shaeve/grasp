"""BM25 lexical index per book (ARCHITECTURE.md §6.2, Decision Ledger #4).

The index is built at ingest time from the same chunks written to Chroma, then
pickled into sqlite keyed by `book_id`. `BM25Store` loads a book's index once
and caches it in-process; a re-ingest (content-hash mismatch) overwrites the
blob so the lexical index never drifts from the vector index.

Tokenizer is deliberately simple (lowercase + alphanumeric runs) — BM25 should
NOT share the LLM tokenizer.
"""

from __future__ import annotations

import os
import pickle
import re
import sqlite3
import time
from contextlib import closing
from pathlib import Path
from typing import Any

from rank_bm25 import BM25Okapi

from retrieval.base import Hit

_TOKEN = re.compile(r"[a-z0-9]+")


def tokenize(text: str) -> list[str]:
    """Lowercase + alphanumeric-run tokenizer used for both corpus and query."""
    return _TOKEN.findall(text.lower())


class BM25Index:
    """A picklable BM25Okapi index plus the payload needed to return Hits."""

    def __init__(
        self,
        chunk_ids: list[str],
        texts: list[str],
        metadatas: list[dict[str, Any]],
    ) -> None:
        self.chunk_ids = chunk_ids
        self.texts = texts
        self.metadatas = metadatas
        self._bm25 = BM25Okapi([tokenize(t) for t in texts]) if texts else None

    def __len__(self) -> int:
        return len(self.chunk_ids)

    def search(self, query: str, top_n: int) -> list[Hit]:
        """Top-n chunks by BM25 score (descending)."""
        if self._bm25 is None or not self.texts:
            return []
        scores = self._bm25.get_scores(tokenize(query))
        order = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)
        return [
            Hit(self.chunk_ids[i], self.texts[i], self.metadatas[i], float(scores[i]))
            for i in order[:top_n]
        ]


def _default_db_path() -> Path:
    explicit = os.getenv("BM25_DB_PATH")
    if explicit:
        return Path(explicit)
    chroma = Path(os.getenv("CHROMA_PERSIST_DIR", "./chroma_data"))
    return chroma / "bm25_index.sqlite"


class BM25Store:
    """Persist BM25 indexes as sqlite blobs, cached per process."""

    def __init__(self, db_path: str | os.PathLike[str] | None = None) -> None:
        self.db_path = Path(db_path) if db_path is not None else _default_db_path()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._cache: dict[str, BM25Index] = {}
        with closing(self._connect()) as conn, conn:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS bm25 ("
                "  book_id    TEXT PRIMARY KEY,"
                "  blob       BLOB NOT NULL,"
                "  created_at REAL NOT NULL)"
            )

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=30)
        conn.execute("PRAGMA journal_mode=WAL")
        return conn

    def put(self, book_id: str, index: BM25Index) -> None:
        blob = pickle.dumps(index, protocol=pickle.HIGHEST_PROTOCOL)
        with closing(self._connect()) as conn, conn:
            conn.execute(
                "INSERT INTO bm25 (book_id, blob, created_at) VALUES (?, ?, ?) "
                "ON CONFLICT(book_id) DO UPDATE SET "
                "blob = excluded.blob, created_at = excluded.created_at",
                (book_id, blob, time.time()),
            )
        self._cache[book_id] = index

    def delete(self, book_id: str) -> None:
        """Remove a book's BM25 blob and drop it from the process cache."""
        with closing(self._connect()) as conn, conn:
            conn.execute("DELETE FROM bm25 WHERE book_id = ?", (book_id,))
        self._cache.pop(book_id, None)

    def get(self, book_id: str) -> BM25Index | None:
        """Return the cached index, loading (and caching) from sqlite if needed."""
        cached = self._cache.get(book_id)
        if cached is not None:
            return cached
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT blob FROM bm25 WHERE book_id = ?", (book_id,)
            ).fetchone()
        if not row:
            return None
        index: BM25Index = pickle.loads(row[0])
        self._cache[book_id] = index
        return index

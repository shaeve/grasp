"""Query rewriting (Decision Ledger #6).

One Groq call that expands a reader's question into a retrieval query with the
domain synonyms a book would actually use. Prompt is versioned on disk
(`prompts/retrieval/query_rewrite/v1.md`) so a prompt edit invalidates prior
experiment rows rather than silently changing results.

Cache is a bounded in-memory LRU keyed by the query hash — the disk-backed cache
is Phase 5.
"""

from __future__ import annotations

import hashlib
import os
from collections import OrderedDict
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from monitoring.logging import get_logger

# The app runs with cwd=backend, but notebooks/scripts run from elsewhere and a
# bare load_dotenv() would silently find no .env -> no client -> passthrough.
# Load the CWD-relative file first, then backend/.env explicitly (load_dotenv
# never overrides an already-set var, so this order is safe).
load_dotenv()
load_dotenv(Path(__file__).resolve().parents[1] / ".env")
log = get_logger("retrieval.query_rewriter")

GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")

PROMPT_VERSION = "v1"
PROMPT_PATH = (
    Path(__file__).resolve().parents[2]
    / "prompts" / "retrieval" / "query_rewrite" / f"{PROMPT_VERSION}.md"
)

_CACHE_MAX = 512


class QueryRewriter:
    def __init__(
        self,
        client: Any | None = None,
        model: str = GROQ_MODEL,
        prompt_path: Path | None = None,
    ) -> None:
        if client is None and GROQ_API_KEY:
            from groq import Groq

            client = Groq(api_key=GROQ_API_KEY)
        self.client = client
        self.model = model
        self.prompt_path = prompt_path or PROMPT_PATH
        self._template = self.prompt_path.read_text(encoding="utf-8")
        self._cache: OrderedDict[str, str] = OrderedDict()

    @staticmethod
    def _key(query: str) -> str:
        return hashlib.sha1(query.strip().lower().encode("utf-8")).hexdigest()

    def _remember(self, key: str, value: str) -> None:
        self._cache[key] = value
        self._cache.move_to_end(key)
        while len(self._cache) > _CACHE_MAX:
            self._cache.popitem(last=False)

    def rewrite(self, query: str) -> str:
        """Return the expanded retrieval query (falls back to `query` on error)."""
        key = self._key(query)
        cached = self._cache.get(key)
        if cached is not None:
            self._cache.move_to_end(key)
            return cached
        if self.client is None:
            return query
        try:
            msg = self.client.chat.completions.create(
                model=self.model,
                max_tokens=160,
                temperature=0.0,
                messages=[
                    {"role": "user", "content": self._template.format(question=query)}
                ],
            )
            rewritten = (msg.choices[0].message.content or "").strip().splitlines()
            out = rewritten[0].strip() if rewritten else ""
        except Exception as exc:
            log.info("query_rewrite.failed", error=str(exc))
            return query
        if not out:
            return query
        self._remember(key, out)
        return out


_REWRITER: QueryRewriter | None = None


def get_query_rewriter() -> QueryRewriter:
    """Process-wide rewriter (keeps the LRU warm across requests)."""
    global _REWRITER
    if _REWRITER is None:
        _REWRITER = QueryRewriter()
    return _REWRITER

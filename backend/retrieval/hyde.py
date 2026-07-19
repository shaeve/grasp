"""HyDE — Hypothetical Document Embeddings (Decision Ledger #7).

One Groq call turns the question into a short hypothetical *passage*, which is
embedded instead of the raw question for the VECTOR branch. The idea is to close
the question/answer asymmetry in embedding space.

BM25 keeps the literal (or rewritten) query — a hypothetical passage is noise for
lexical matching. Composable with query rewriting: rewrite runs first, then HyDE
generates its passage from the rewritten query.

Prompt is versioned on disk (`prompts/retrieval/hyde/v1.md`).
"""

from __future__ import annotations

import hashlib
import os
from collections import OrderedDict
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from monitoring.logging import get_logger

# See query_rewriter: a bare load_dotenv() finds nothing when the caller's cwd is
# not backend/, which would silently disable the LLM and make experiments no-ops.
load_dotenv()
load_dotenv(Path(__file__).resolve().parents[1] / ".env")
log = get_logger("retrieval.hyde")

GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")

PROMPT_VERSION = "v1"
PROMPT_PATH = (
    Path(__file__).resolve().parents[2]
    / "prompts" / "retrieval" / "hyde" / f"{PROMPT_VERSION}.md"
)

_CACHE_MAX = 512


class HyDE:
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

    def hypothesize(self, query: str) -> str:
        """Return a hypothetical answer passage (falls back to `query` on error)."""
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
                max_tokens=220,
                temperature=0.0,
                messages=[
                    {"role": "user", "content": self._template.format(question=query)}
                ],
            )
            out = (msg.choices[0].message.content or "").strip()
        except Exception as exc:
            log.info("hyde.failed", error=str(exc))
            return query
        if not out:
            return query
        self._remember(key, out)
        return out


_HYDE: HyDE | None = None


def get_hyde() -> HyDE:
    """Process-wide HyDE generator (keeps the LRU warm across requests)."""
    global _HYDE
    if _HYDE is None:
        _HYDE = HyDE()
    return _HYDE

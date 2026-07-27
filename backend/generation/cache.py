"""Disk-backed cache for generated answers (Decision Ledger #9).

Repeat questions should not pay the full LLM round-trip twice. The cache is keyed
so that *any* change which could change the answer changes the key — the book's
content, the feature, the model, the retrieval configuration, the prompt text,
and the (normalised) query. Change any one and you get a miss, which is the safe
default: a stale answer is worse than a recomputed one.

    cache_key = sha256(
        book_content_hash | feature | model |
        retrieval_config_hash | prompt_content_hash | query_normalized
    )

The stored value is the full response object (answer text + citations +
metadata), so a hit can be served without touching retrieval or the LLM.

This module deliberately imports nothing heavy (no Groq, no Chroma) so it is
unit-testable in isolation and cheap to import.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from diskcache import Cache

# 30 days. Long enough that a warm eval set stays warm; short enough that a
# months-old answer to a re-ingested book eventually expires on its own.
DEFAULT_TTL_SECONDS = 30 * 24 * 60 * 60

# Separator that cannot appear in a hex digest or a feature/model name, so the
# concatenation is unambiguous (no "a"+"bc" == "ab"+"c" collisions).
_SEP = "|"

_WS = re.compile(r"\s+")


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def normalize_query(query: str) -> str:
    """Lowercase + collapse whitespace so trivial variants share a cache entry.

    Intentionally conservative: it does not stem, strip punctuation, or reorder
    words, because those can change meaning and we would rather miss than serve a
    subtly wrong cached answer.
    """
    return _WS.sub(" ", query.strip().lower())


def hash_config(config: Mapping[str, Any]) -> str:
    """Stable hash of a config mapping (order-independent).

    Used for both the retrieval config and any other structured input; JSON with
    sorted keys makes `{a:1,b:2}` and `{b:2,a:1}` hash identically.
    """
    return _sha256(json.dumps(config, sort_keys=True, default=str))


def hash_text(text: str) -> str:
    """Hash of a prompt template / book content string."""
    return _sha256(text)


def cache_key(
    *,
    book_content_hash: str,
    feature: str,
    model: str,
    retrieval_config_hash: str,
    prompt_content_hash: str,
    query: str,
) -> str:
    """Deterministic cache key. Same inputs -> same key, always."""
    parts = [
        book_content_hash,
        feature,
        model,
        retrieval_config_hash,
        prompt_content_hash,
        normalize_query(query),
    ]
    return _sha256(_SEP.join(parts))


def build_request_key(
    *,
    book_content_hash: str,
    feature: str,
    model: str,
    retrieval_config: Mapping[str, Any],
    system_prompt: str,
    query: str,
) -> str:
    """Convenience wrapper: hash the retrieval config + prompt, then key.

    The caller passes the raw retrieval-config mapping and the prompt *text*; this
    folds them to their hashes so the request site never has to remember to hash
    them the same way twice.
    """
    return cache_key(
        book_content_hash=book_content_hash,
        feature=feature,
        model=model,
        retrieval_config_hash=hash_config(retrieval_config),
        prompt_content_hash=hash_text(system_prompt),
        query=query,
    )


class GenerationCache:
    """Thin wrapper over `diskcache.Cache` with hit/miss accounting.

    diskcache is process- and thread-safe (SQLite-backed) and survives restarts,
    which matches how the rest of the app persists state (see `stores/`).
    """

    def __init__(
        self,
        directory: str | Path | None = None,
        ttl_seconds: int = DEFAULT_TTL_SECONDS,
    ) -> None:
        self.directory = str(
            directory or os.getenv("GENERATION_CACHE_DIR", "./cache/generation")
        )
        self.ttl_seconds = ttl_seconds
        self._cache = Cache(self.directory)
        self.hits = 0
        self.misses = 0

    def get(self, key: str) -> dict[str, Any] | None:
        value = self._cache.get(key, default=None)
        if value is None:
            self.misses += 1
            return None
        self.hits += 1
        return value  # type: ignore[no-any-return]

    def set(self, key: str, value: dict[str, Any]) -> None:
        self._cache.set(key, value, expire=self.ttl_seconds)

    def clear(self) -> int:
        """Drop every entry; returns the number removed. Used by eval warm-up."""
        return int(self._cache.clear())

    def reset_stats(self) -> None:
        self.hits = 0
        self.misses = 0

    @property
    def hit_rate(self) -> float:
        total = self.hits + self.misses
        return round(self.hits / total, 4) if total else 0.0

    def close(self) -> None:
        self._cache.close()


_CACHE: GenerationCache | None = None


def get_cache() -> GenerationCache:
    """Process-wide singleton, mirroring the service singletons in `main.py`."""
    global _CACHE
    if _CACHE is None:
        _CACHE = GenerationCache()
    return _CACHE

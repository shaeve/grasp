"""Process-wide SentenceTransformer cache.

ARCHITECTURE.md §3 item 1: the old code loaded one `SentenceTransformer` in
`ingest.py` and a second in `retriever.py`, doubling RAM and cold-start time.
This registry caches exactly one model instance per model name, so every caller
that asks for the same name shares a single in-memory model.
"""

from __future__ import annotations

import threading

from sentence_transformers import SentenceTransformer

_CACHE: dict[str, SentenceTransformer] = {}
_LOCK = threading.Lock()


def get_embedder(name: str) -> SentenceTransformer:
    """Return a cached `SentenceTransformer` for `name`.

    The first call for a given name loads the model (heavy); subsequent calls
    return the same instance. Thread-safe via double-checked locking.
    """
    model = _CACHE.get(name)
    if model is None:
        with _LOCK:
            model = _CACHE.get(name)
            if model is None:
                model = SentenceTransformer(name)
                _CACHE[name] = model
    return model


def loaded_model_names() -> list[str]:
    """Names currently held in the cache (for tests and diagnostics)."""
    return list(_CACHE)

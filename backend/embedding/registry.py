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


# --- instruction prefixes (Phase 3 #3) ---------------------------------------
# BGE/E5 want an instruction prefix on the QUERY side; some (E5) also prefix
# passages. MiniLM wants none. Prefixes are applied automatically by the encode
# helpers so callers don't have to remember per-model quirks.
_QUERY_PREFIXES = {
    "BAAI/bge-large-en-v1.5": "Represent this sentence for searching relevant passages: ",
    "BAAI/bge-base-en-v1.5": "Represent this sentence for searching relevant passages: ",
    "intfloat/e5-large-v2": "query: ",
    "intfloat/e5-base-v2": "query: ",
}
_PASSAGE_PREFIXES = {
    "intfloat/e5-large-v2": "passage: ",
    "intfloat/e5-base-v2": "passage: ",
}


def query_prefix(name: str) -> str:
    return _QUERY_PREFIXES.get(name, "")


def passage_prefix(name: str) -> str:
    return _PASSAGE_PREFIXES.get(name, "")


def encode_query(name: str, text: str) -> list[float]:
    """Embed a query, applying the model's query-side instruction prefix."""
    model = get_embedder(name)
    vec = model.encode(query_prefix(name) + text, normalize_embeddings=True)
    return vec.tolist()


def encode_passages(name: str, texts: list[str]) -> list[list[float]]:
    """Embed passages, applying the model's passage-side prefix (if any)."""
    model = get_embedder(name)
    prefix = passage_prefix(name)
    vecs = model.encode(
        [prefix + t for t in texts], normalize_embeddings=True, show_progress_bar=False
    )
    return vecs.tolist()

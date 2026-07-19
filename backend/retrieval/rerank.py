"""Cross-encoder reranking (Decision Ledger #5).

Wraps `BAAI/bge-reranker-v2-m3` behind the same registry pattern as the
bi-encoders: one CrossEncoder per model name per process. The model is ~2.3 GB,
so `RetrievalServiceV2` loads it eagerly at boot (and logs the load time) rather
than letting the first user request pay the cold start.
"""

from __future__ import annotations

import threading
import time
from typing import Any

from monitoring.logging import get_logger
from retrieval.base import Hit

log = get_logger("retrieval.rerank")

DEFAULT_RERANKER = "BAAI/bge-reranker-v2-m3"

_CACHE: dict[str, Any] = {}
_LOCK = threading.Lock()


def get_cross_encoder(name: str) -> Any:
    """Process-wide cached CrossEncoder (mirrors embedding.registry)."""
    model = _CACHE.get(name)
    if model is None:
        with _LOCK:
            model = _CACHE.get(name)
            if model is None:
                from sentence_transformers import CrossEncoder

                started = time.perf_counter()
                model = CrossEncoder(name)
                _CACHE[name] = model
                log.info(
                    "reranker.loaded",
                    model=name,
                    load_ms=round((time.perf_counter() - started) * 1000, 1),
                )
    return model


class CrossEncoderReranker:
    def __init__(self, model_name: str = DEFAULT_RERANKER) -> None:
        self.model_name = model_name

    def load(self) -> None:
        """Eagerly materialise the model (used at service boot)."""
        get_cross_encoder(self.model_name)

    def rerank(self, query: str, hits: list[Hit], top_k: int) -> list[Hit]:
        """Score every (query, chunk) pair and keep the top_k by relevance."""
        if not hits:
            return []
        model = get_cross_encoder(self.model_name)
        scores = model.predict([[query, h.text] for h in hits])
        order = sorted(
            range(len(hits)), key=lambda i: float(scores[i]), reverse=True
        )[:top_k]
        return [
            Hit(hits[i].chunk_id, hits[i].text, hits[i].metadata, float(scores[i]))
            for i in order
        ]

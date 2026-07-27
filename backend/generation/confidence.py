"""Confidence scoring + low-confidence refusal (Decision Ledger #11).

Phase 3 rejected the cross-encoder reranker, so there is no reranker score to
threshold on. The available signal is the **top-1 RRF fusion score** already
attached to each hybrid chunk (`hybrid.fuse` sets `Hit.score`). We normalise it
to 0..1 by dividing by `1/rrf_k` — the scale the spec fixes — and clamp:

    confidence = clamp( top1_rrf_score / (1 / rrf_k) , 0, 1)
               = clamp( top1_rrf_score * rrf_k , 0, 1)

A top-1 hit ranked first in *both* branches scores 2/(rrf_k+1); one branch only
scores 1/(rrf_k+1); so in practice confidence sits near 1.0 whenever retrieval
returned anything at rank 0. That is the honest limitation of a rank-based
proxy: because vector search always returns nearest neighbours, an out-of-scope
query still retrieves *something*, and its confidence is only low when the two
branches disagree or BM25 finds no lexical anchor. Whether that is enough to
separate the 4 OOS eval questions from the in-scope ones is an empirical
question answered — and the threshold calibrated — in Phase 5 C6, not asserted
here. The LLM's own "ZERO HALLUCINATION PROTOCOL" refusal remains the primary
guard; this numeric gate is the belt-and-suspenders second line.

`build_refusal` returns the structured payload the API emits when confidence is
below `settings.min_confidence`.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

REFUSAL_REASON = "insufficient_evidence"
_PREVIEW_WIDTH = 200
_PREVIEW_COUNT = 3


def rrf_confidence(top_score: float, rrf_k: int) -> float:
    """Normalise a top-1 RRF fusion score to 0..1 (see module docstring)."""
    if rrf_k <= 0:
        return 0.0
    return max(0.0, min(1.0, top_score * rrf_k))


def confidence_from_chunks(chunks: Sequence[Mapping[str, Any]], rrf_k: int) -> float:
    """Confidence of a retrieval result: the normalised top-1 fusion score.

    Chunks arrive already ranked (highest fusion score first), so the first
    chunk is the top-1 hit. Empty retrieval is zero confidence.
    """
    if not chunks:
        return 0.0
    top_score = float(chunks[0].get("score", 0.0) or 0.0)
    return round(rrf_confidence(top_score, rrf_k), 4)


def _preview(chunks: Sequence[Mapping[str, Any]], n: int = _PREVIEW_COUNT) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for c in list(chunks)[:n]:
        meta = c.get("metadata", {}) or {}
        text = str(c.get("text", ""))
        out.append(
            {
                "chapter": meta.get("chapter_number"),
                "page": meta.get("page_number"),
                "preview": text[:_PREVIEW_WIDTH],
            }
        )
    return out


def build_refusal(
    confidence: float,
    chunks: Sequence[Mapping[str, Any]],
    reason: str = REFUSAL_REASON,
) -> dict[str, Any]:
    """Structured low-confidence refusal payload.

    Keeps the standard `/chat` keys (`citations`, `citation_warning`) as empty
    values so the response stays additive-compatible — no field the client
    already reads disappears on a refusal.
    """
    return {
        "answer": None,
        "refused": True,
        "reason": reason,
        "confidence": confidence,
        "retrieved": _preview(chunks),
        "citations": [],
        "citation_warning": None,
    }

"""Retrieval IR metrics for experiment notebooks (stdlib only, no heavy deps).

Relevance is content-based: a retrieved chunk is relevant to a question if it
contains one of the question's gold evidence phrases. This is chunker- and
embedder-agnostic, so the same v2 dataset scores every experiment fairly
(chunk_ids are `sha1(text[:200])` and therefore change with the chunker, so they
cannot serve as static ground truth — see datasets/sample_book).
"""

from __future__ import annotations

import re

_WS = re.compile(r"\s+")


def _norm(text: str) -> str:
    return _WS.sub(" ", text.lower()).strip()


def _first_relevant_rank(ranked_texts: list[str], evidence: str) -> int | None:
    ev = _norm(evidence)
    for i, t in enumerate(ranked_texts):
        if ev in _norm(t):
            return i + 1  # 1-indexed rank
    return None


def recall_at_k(ranked_texts: list[str], gold_evidence: list[str], k: int) -> float:
    """Fraction of gold evidence phrases whose containing chunk is in the top-k."""
    if not gold_evidence:
        return 1.0
    top = ranked_texts[:k]
    found = sum(
        1 for ev in gold_evidence if _first_relevant_rank(top, ev) is not None
    )
    return round(found / len(gold_evidence), 4)


def hit_at_k(ranked_texts: list[str], gold_evidence: list[str], k: int) -> float:
    """1.0 if any gold evidence phrase appears in the top-k, else 0.0."""
    if not gold_evidence:
        return 1.0
    top = ranked_texts[:k]
    return 1.0 if any(_first_relevant_rank(top, ev) for ev in gold_evidence) else 0.0


def precision_at_k(ranked_texts: list[str], gold_evidence: list[str], k: int) -> float:
    """Fraction of the top-k chunks that contain some gold evidence phrase."""
    if not gold_evidence or k == 0:
        return 0.0
    top = ranked_texts[:k]
    relevant = sum(
        1 for t in top if any(_norm(ev) in _norm(t) for ev in gold_evidence)
    )
    return round(relevant / len(top), 4) if top else 0.0


def mrr(ranked_texts: list[str], gold_evidence: list[str]) -> float:
    """Reciprocal rank of the first chunk containing any gold evidence phrase."""
    if not gold_evidence:
        return 0.0
    ranks = [
        r for r in (_first_relevant_rank(ranked_texts, ev) for ev in gold_evidence)
        if r is not None
    ]
    return round(1.0 / min(ranks), 4) if ranks else 0.0


def percentile(values: list[float], pct: float) -> float:
    """Nearest-rank percentile (e.g. pct=50 -> p50, pct=95 -> p95)."""
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, int(round((pct / 100.0) * (len(ordered) - 1))))
    return round(ordered[idx], 2)

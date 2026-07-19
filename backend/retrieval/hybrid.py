"""Reciprocal Rank Fusion of the vector and BM25 branches (Decision Ledger #4).

RRF is rank-based, so the two branches' incomparable score scales (cosine vs
BM25) never need normalising: score(d) = sum over branches of 1 / (k + rank).
k = 60 is the standard constant from the original RRF paper.
"""

from __future__ import annotations

from collections import defaultdict

from retrieval.base import Hit

RRF_K = 60


def reciprocal_rank_fusion(
    rankings: list[list[str]], k: int = RRF_K
) -> dict[str, float]:
    """Fuse ranked chunk_id lists into {chunk_id: rrf_score}."""
    scores: dict[str, float] = defaultdict(float)
    for ranking in rankings:
        for rank, chunk_id in enumerate(ranking):
            scores[chunk_id] += 1.0 / (k + rank + 1)
    return dict(scores)


def fuse(
    vector_hits: list[Hit],
    bm25_hits: list[Hit],
    rrf_k: int = RRF_K,
    top_n: int = 30,
) -> list[Hit]:
    """RRF-fuse both branches and return the top-n unique hits."""
    by_id: dict[str, Hit] = {}
    for hit in [*vector_hits, *bm25_hits]:
        by_id.setdefault(hit.chunk_id, hit)
    scores = reciprocal_rank_fusion(
        [[h.chunk_id for h in vector_hits], [h.chunk_id for h in bm25_hits]], rrf_k
    )
    ordered = sorted(scores, key=lambda cid: scores[cid], reverse=True)[:top_n]
    return [
        Hit(cid, by_id[cid].text, by_id[cid].metadata, scores[cid]) for cid in ordered
    ]

"""Optional post-rerank MMR diversification (OFF by default).

Kept available so diversity can be measured as a sub-experiment, but it is not
a top-level Decision Ledger row. Runs AFTER reranking, on the final candidate
set, re-embedding those few texts with the query model.
"""

from __future__ import annotations

import numpy as np

from embedding.registry import get_embedder
from retrieval.base import Hit


def mmr_diversify(
    query: str,
    hits: list[Hit],
    model_name: str,
    k: int,
    lam: float = 0.7,
) -> list[Hit]:
    """Maximal Marginal Relevance selection of k hits (lam=1 -> pure relevance)."""
    if len(hits) <= k or not hits:
        return hits[:k]
    model = get_embedder(model_name)
    embs = np.asarray(
        model.encode([h.text for h in hits], normalize_embeddings=True,
                     show_progress_bar=False)
    )
    qv = np.asarray(model.encode(query, normalize_embeddings=True))
    q_sim = embs @ qv

    selected: list[int] = [int(np.argmax(q_sim))]
    remaining = [i for i in range(len(hits)) if i not in selected]
    while len(selected) < k and remaining:
        best_i, best_score = remaining[0], -1e9
        for i in remaining:
            diversity = max(float(embs[i] @ embs[j]) for j in selected)
            score = lam * float(q_sim[i]) - (1.0 - lam) * diversity
            if score > best_score:
                best_score, best_i = score, i
        selected.append(best_i)
        remaining.remove(best_i)
    return [hits[i] for i in selected]

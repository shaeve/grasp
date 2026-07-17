"""Pure scoring helpers for the RAG eval harness — stdlib only, no LLM.

Kept free of heavy imports so the metric logic is fast to unit-test in isolation.

- Recall@5 is computed by **gold evidence-phrase overlap**: each question carries
  a short phrase that appears verbatim in the book, and a retrieved chunk counts
  as relevant if it contains that phrase. This is chunker-agnostic, so the same
  questions.jsonl scores the legacy pipeline and the Docling pipeline fairly.
- The faithfulness proxy flags sentences in the generated answer whose content
  words are not sufficiently covered by the retrieved chunks ("non-quoted
  claims").
"""

from __future__ import annotations

import re
from typing import Any

_WS = re.compile(r"\s+")
_WORD = re.compile(r"[a-z0-9]+")
_SENT_SPLIT = re.compile(r"(?<=[.!?])\s+")


def normalize(text: str) -> str:
    """Lowercase and collapse whitespace (punctuation preserved)."""
    return _WS.sub(" ", text.lower()).strip()


def chunk_contains_evidence(chunk_text: str, evidence: str) -> bool:
    return normalize(evidence) in normalize(chunk_text)


def recall_at_k(retrieved_texts: list[str], evidence: str) -> int:
    """1 if any retrieved chunk contains the gold evidence phrase, else 0."""
    return int(any(chunk_contains_evidence(t, evidence) for t in retrieved_texts))


def recall_at_k_multi(retrieved_texts: list[str], gold_evidence: list[str]) -> float:
    """Fraction of gold evidence phrases whose containing chunk is retrieved.

    Single-hop (1 phrase) -> 0.0/1.0; multi-hop (N phrases) needs all N chunks
    retrieved for 1.0. Questions with no gold evidence (out-of-scope) return 1.0
    and should be excluded by the caller.
    """
    if not gold_evidence:
        return 1.0
    found = sum(
        1 for ev in gold_evidence
        if any(chunk_contains_evidence(t, ev) for t in retrieved_texts)
    )
    return round(found / len(gold_evidence), 3)


def _words(text: str) -> set[str]:
    return set(_WORD.findall(text.lower()))


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENT_SPLIT.split(text) if s.strip()]


def sentence_grounded(
    sentence: str, context_words: set[str], threshold: float = 0.6
) -> bool:
    sw = _words(sentence)
    if len(sw) < 4:  # too short to score (headers, "Understood.", etc.)
        return True
    overlap = len(sw & context_words) / len(sw)
    return overlap >= threshold


def faithfulness_proxy(
    answer: str, retrieved_texts: list[str], threshold: float = 0.6
) -> dict[str, Any]:
    """Heuristic groundedness of an answer against its retrieved context.

    A sentence is grounded if >= `threshold` of its content words appear in the
    union of retrieved chunks; otherwise it is an unsupported ("non-quoted")
    claim. `has_unsupported_claim` answers the spec question directly.
    """
    ctx: set[str] = set()
    for t in retrieved_texts:
        ctx |= _words(t)
    scored = [s for s in _sentences(answer) if len(_words(s)) >= 4]
    unsupported = [s for s in scored if not sentence_grounded(s, ctx, threshold)]
    total = len(scored)
    grounded = total - len(unsupported)
    return {
        "total_claims": total,
        "grounded_claims": grounded,
        "unsupported_claims": len(unsupported),
        "grounded_ratio": round(grounded / total, 3) if total else 1.0,
        "has_unsupported_claim": bool(unsupported),
        "unsupported_examples": unsupported[:3],
    }


def aggregate(per_question: list[dict[str, Any]]) -> dict[str, Any]:
    """Roll up per-question results.

    Recall is averaged over scored (in-scope) questions only — entries with a
    None `recall_at_5` (out-of-scope) are skipped. Faithfulness is averaged over
    answered questions.
    """
    n = len(per_question)
    recalls = [q["recall_at_5"] for q in per_question if q.get("recall_at_5") is not None]
    scored = len(recalls)
    recall = sum(recalls) / scored if scored else 0.0
    faiths = [q["faithfulness"] for q in per_question if q.get("faithfulness")]
    m = len(faiths)
    faithful = sum(0 if f["has_unsupported_claim"] else 1 for f in faiths) / m if m else 0.0
    avg_ratio = sum(f["grounded_ratio"] for f in faiths) / m if m else 0.0
    return {
        "n": n,
        "scored": scored,
        "answered": m,
        "recall_at_5": round(recall, 3),
        "faithfulness_proxy": round(faithful, 3),
        "avg_grounded_ratio": round(avg_ratio, 3),
    }

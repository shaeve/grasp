"""Unit tests for confidence scoring + refusal (Decision Ledger #11)."""

import pytest

from generation.confidence import (
    REFUSAL_REASON,
    build_refusal,
    confidence_from_chunks,
    rrf_confidence,
)

RRF_K = 60


def test_rrf_confidence_normalizes_and_clamps():
    # Rank-0 in one branch: 1/(60+1) -> *60 = 60/61 ~= 0.984.
    assert rrf_confidence(1 / 61, RRF_K) == pytest.approx(60 / 61)
    # Rank-0 in both branches: 2/61 -> *60 = 1.97 -> clamped to 1.0.
    assert rrf_confidence(2 / 61, RRF_K) == 1.0
    # Zero / non-positive rrf_k guarded.
    assert rrf_confidence(0.0, RRF_K) == 0.0
    assert rrf_confidence(0.05, 0) == 0.0


def test_confidence_from_chunks_uses_top1():
    chunks = [{"score": 2 / 61, "text": "top"}, {"score": 1 / 61, "text": "second"}]
    assert confidence_from_chunks(chunks, RRF_K) == 1.0


def test_confidence_empty_retrieval_is_zero():
    assert confidence_from_chunks([], RRF_K) == 0.0


def test_confidence_missing_score_is_zero():
    assert confidence_from_chunks([{"text": "no score"}], RRF_K) == 0.0


def test_low_score_falls_below_default_threshold():
    # A deliberately tiny fusion score models a genuinely weak top hit.
    conf = confidence_from_chunks([{"score": 0.001, "text": "weak"}], RRF_K)
    assert conf < 0.15  # would refuse at the default min_confidence


def test_build_refusal_shape():
    chunks = [
        {"score": 0.001, "text": "alpha " * 60,
         "metadata": {"chapter_number": 2, "page_number": 5}},
        {"score": 0.0005, "text": "beta",
         "metadata": {"chapter_number": 3, "page_number": 9}},
        {"score": 0.0004, "text": "gamma", "metadata": {}},
        {"score": 0.0003, "text": "delta", "metadata": {}},
    ]
    payload = build_refusal(0.06, chunks)
    assert payload["answer"] is None
    assert payload["refused"] is True
    assert payload["reason"] == REFUSAL_REASON
    assert payload["confidence"] == 0.06
    # Standard keys preserved so the response stays additive-compatible.
    assert payload["citations"] == []
    assert payload["citation_warning"] is None
    # Only the top 3 previews, each truncated.
    assert len(payload["retrieved"]) == 3
    assert payload["retrieved"][0] == {
        "chapter": 2,
        "page": 5,
        "preview": ("alpha " * 60)[:200],
    }
    assert len(payload["retrieved"][0]["preview"]) == 200

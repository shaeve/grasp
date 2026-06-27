"""Unit tests for the eval harness scoring functions."""

from tests.eval.eval_metrics import (
    aggregate,
    chunk_contains_evidence,
    faithfulness_proxy,
    recall_at_k,
)


def test_chunk_contains_evidence_is_case_and_space_insensitive():
    assert chunk_contains_evidence("The depth is 412  FATHOMS deep.", "412 fathoms")
    assert not chunk_contains_evidence("nothing relevant here", "412 fathoms")


def test_recall_at_k_hits_when_any_chunk_matches():
    chunks = ["irrelevant text", "the Hollow of Sef lies at 412 fathoms"]
    assert recall_at_k(chunks, "412 fathoms") == 1
    assert recall_at_k(["alpha", "beta"], "412 fathoms") == 0


def test_faithfulness_proxy_flags_ungrounded_sentence():
    ctx = ["The Amber Current moves at three knots in summer."]
    ok = faithfulness_proxy("The Amber Current moves at three knots in summer.", ctx)
    assert ok["has_unsupported_claim"] is False
    assert ok["grounded_ratio"] == 1.0

    bad = faithfulness_proxy("Dragons rule the northern sky and breathe cold fire.", ctx)
    assert bad["has_unsupported_claim"] is True


def test_aggregate_rolls_up_and_skips_unanswered():
    per_q = [
        {"recall_at_5": 1, "faithfulness": {"has_unsupported_claim": False, "grounded_ratio": 1.0}},
        {"recall_at_5": 0, "faithfulness": {"has_unsupported_claim": True, "grounded_ratio": 0.5}},
        {"recall_at_5": 1, "faithfulness": None},  # unanswered -> excluded from faithfulness
    ]
    agg = aggregate(per_q)
    assert agg["n"] == 3
    assert agg["answered"] == 2
    assert agg["recall_at_5"] == round(2 / 3, 3)
    assert agg["faithfulness_proxy"] == 0.5

"""Unit tests for citation enforcement (Decision Ledger #10)."""

import importlib

import pytest

from generation import citation_check as cc
from generation.citation_check import check_citations, extract_quotes, partial_ratio

# A small retrieved-chunk set. The verbatim sentence lives in chunk 2.
CHUNKS = [
    {"text": "Chapter 1 introduces the ship's rigging and the crew's daily watch."},
    {
        "text": (
            "As recorded in the log, the mariner measured the trench at "
            "412 fathoms during the night watch before the storm arrived."
        )
    },
]


def test_extract_double_and_evidence_single_quotes():
    answer = (
        'The depth is notable. As the text states in Chapter 2: '
        "'the mariner measured the trench at 412 fathoms'. "
        'It also mentions the "daily watch" of the crew.'
    )
    quotes = extract_quotes(answer)
    assert "the mariner measured the trench at 412 fathoms" in quotes
    assert "daily watch" in quotes


def test_extract_ignores_contractions_and_short_spans():
    # "crew's" / "it's" must not be treated as quotes; bare single quotes only
    # count after a colon. "ok" is below MIN_QUOTE_LEN.
    answer = "The crew's watch was steady and it's fine. He said \"ok\" then left."
    assert extract_quotes(answer) == []


def test_matching_quote_verifies_clean():
    answer = 'As the text states in Chapter 2: \'the mariner measured the trench at 412 fathoms\'.'
    result = check_citations(answer, CHUNKS)
    assert result.verified is True
    assert result.action == "ok"
    assert result.citation_warning is None
    assert result.checked_quotes == 1


def test_near_match_still_verifies_via_fuzzy():
    # Whitespace + minor punctuation drift; partial_ratio should stay >= 90.
    answer = 'The log notes: "the  mariner measured the trench at 412 fathoms,"'
    result = check_citations(answer, CHUNKS)
    assert result.verified is True


def test_hallucinated_quote_paraphrased_by_default():
    answer = 'As the text states in Chapter 3: \'the captain drank grog at dawn\'.'
    result = check_citations(answer, CHUNKS)
    assert result.verified is False
    assert result.action == "paraphrased"
    assert result.failed_quotes == ["the captain drank grog at dawn"]
    # The fabricated span is no longer presented as a verbatim quote.
    assert "'the captain drank grog at dawn'" not in result.answer
    assert "the captain drank grog at dawn" in result.answer
    assert result.citation_warning is not None


def test_hallucinated_quote_refuse_mode():
    answer = 'It clearly says "the sea serpent swallowed the mast whole".'
    result = check_citations(answer, CHUNKS, on_failure="refuse")
    assert result.action == "refuse"
    assert result.verified is False
    assert result.answer == answer  # unchanged; caller handles the refusal


def test_no_quotes_is_trivially_verified():
    result = check_citations("A plain paraphrase with no quoted spans.", CHUNKS)
    assert result.verified is True
    assert result.checked_quotes == 0


def test_mixed_quotes_only_failing_one_is_dequoted():
    answer = (
        'The log says "412 fathoms during the night watch" clearly, '
        'but also "the kraken guarded the reef".'
    )
    result = check_citations(answer, CHUNKS)
    assert result.action == "paraphrased"
    assert result.failed_quotes == ["the kraken guarded the reef"]
    assert '"412 fathoms during the night watch"' in result.answer  # verified one kept
    assert '"the kraken guarded the reef"' not in result.answer


def test_partial_ratio_scale():
    assert partial_ratio("abc", "xxabcxx") == pytest.approx(100.0, abs=0.01)
    assert partial_ratio("", "abc") == 0.0


def test_difflib_fallback_matches_when_rapidfuzz_absent(monkeypatch):
    """Force the stdlib path and confirm the same verdict on the same inputs."""
    monkeypatch.setattr(cc, "_HAVE_RAPIDFUZZ", False)
    strong = partial_ratio("412 fathoms during the night watch", CHUNKS[1]["text"])
    weak = partial_ratio("the kraken guarded the reef", CHUNKS[1]["text"])
    assert strong >= 90.0
    assert weak < 90.0
    importlib.reload(cc)  # restore module state for other tests

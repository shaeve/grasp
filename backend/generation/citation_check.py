"""Citation enforcement (Decision Ledger #10).

The professor prompt asks the LLM to quote the source ("As the text states in
Chapter N: '...'"). A quote that is *not* actually in the retrieved chunks is a
hallucinated citation — it looks exactly like a real one, which is the dangerous
case. After the LLM answers we extract every quoted span and check each against
the chunks that were fed to the model.

Matching is fuzzy on purpose: the LLM often normalises whitespace, fixes a typo,
or quotes across a line break, so an exact substring test would false-positive.
We use rapidfuzz's `partial_ratio` (best-matching substring, 0..100) when it is
installed, and a stdlib `difflib` windowed fallback otherwise — so this module
adds no hard dependency (the phase only permits `diskcache`). Both return the
same 0..100 scale, and the default threshold (90) is calibrated for it.

On failure the default is **paraphrase**: strip the quotation marks off the
unverifiable span so it no longer masquerades as a verbatim citation, and attach
a `citation_warning`. The alternative, **refuse**, hands off to the confidence /
refusal path (C3). Behaviour is configurable; default paraphrase.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any, Literal

try:  # optional accelerator; falls back to stdlib below
    from rapidfuzz.fuzz import partial_ratio as _rf_partial_ratio

    _HAVE_RAPIDFUZZ = True
except ImportError:  # pragma: no cover - exercised via the fallback test
    _HAVE_RAPIDFUZZ = False

DEFAULT_THRESHOLD = 90.0

# Quotes shorter than this match almost anything under partial_ratio, so they are
# not worth enforcing (a single common word is not a citation).
MIN_QUOTE_LEN = 8

OnFailure = Literal["paraphrase", "refuse"]

# Straight and curly double quotes: the primary book-evidence delimiter.
_DOUBLE_QUOTED = re.compile(r"[\"“”]([^\"“”]{3,}?)[\"“”]")
# Single-quoted spans, but ONLY when they follow a colon (the "Chapter N: '...'"
# evidence pattern) so contractions and possessives are never mistaken for quotes.
_EVIDENCE_SINGLE = re.compile(r":\s*[‘']([^‘’']{3,}?)[’']")


@dataclass
class CitationCheck:
    """Outcome of verifying an answer's quotes against the retrieved chunks."""

    answer: str  # possibly de-quoted when action == "paraphrased"
    verified: bool
    action: Literal["ok", "paraphrased", "refuse"]
    citation_warning: str | None = None
    checked_quotes: int = 0
    failed_quotes: list[str] = field(default_factory=list)


def partial_ratio(needle: str, haystack: str) -> float:
    """Best-substring fuzzy ratio in 0..100 (rapidfuzz, or a difflib fallback)."""
    if not needle or not haystack:
        return 0.0
    if _HAVE_RAPIDFUZZ:
        return float(_rf_partial_ratio(needle, haystack))
    return _difflib_partial_ratio(needle, haystack)


def _difflib_partial_ratio(needle: str, haystack: str) -> float:
    """Slide a window the length of the shorter string; take the best ratio."""
    from difflib import SequenceMatcher

    short, long = (needle, haystack) if len(needle) <= len(haystack) else (haystack, needle)
    n = len(short)
    best = 0.0
    for i in range(len(long) - n + 1):
        ratio = SequenceMatcher(None, short, long[i : i + n]).ratio()
        if ratio > best:
            best = ratio
            if best == 1.0:
                break
    return round(best * 100.0, 2)


def extract_quotes(answer: str) -> list[str]:
    """Every quoted span worth checking, in order, de-duplicated."""
    found: list[str] = []
    seen: set[str] = set()
    for pattern in (_DOUBLE_QUOTED, _EVIDENCE_SINGLE):
        for raw in pattern.findall(answer):
            quote = raw.strip()
            if len(quote) >= MIN_QUOTE_LEN and quote not in seen:
                seen.add(quote)
                found.append(quote)
    return found


def _best_score(quote: str, chunk_texts: list[str]) -> float:
    return max((partial_ratio(quote, t) for t in chunk_texts), default=0.0)


def _dequote(answer: str, failed: set[str]) -> str:
    """Remove the surrounding quote marks from any failed span, keep the text."""

    def repl(m: re.Match[str]) -> str:
        inner = m.group(1).strip()
        return m.group(1) if inner in failed else m.group(0)

    answer = _DOUBLE_QUOTED.sub(repl, answer)
    answer = _EVIDENCE_SINGLE.sub(
        lambda m: (": " + m.group(1)) if m.group(1).strip() in failed else m.group(0),
        answer,
    )
    return answer


def check_citations(
    answer: str,
    chunks: Iterable[Mapping[str, Any]],
    *,
    threshold: float = DEFAULT_THRESHOLD,
    on_failure: OnFailure = "paraphrase",
) -> CitationCheck:
    """Verify every quote in `answer` against `chunks`; act on any that fail.

    `chunks` are the retrieved chunk dicts (each with a `text` field) that were
    passed to the LLM — the only text a grounded quote could have come from.
    """
    chunk_texts = [str(c.get("text", "")) for c in chunks]
    quotes = extract_quotes(answer)
    failed = [q for q in quotes if _best_score(q, chunk_texts) < threshold]

    if not failed:
        return CitationCheck(
            answer=answer, verified=True, action="ok", checked_quotes=len(quotes)
        )

    preview = "; ".join(f'"{q[:60]}"' for q in failed)
    if on_failure == "refuse":
        return CitationCheck(
            answer=answer,
            verified=False,
            action="refuse",
            citation_warning=f"{len(failed)} quote(s) not found in the retrieved text: {preview}",
            checked_quotes=len(quotes),
            failed_quotes=failed,
        )

    rewritten = _dequote(answer, set(failed))
    return CitationCheck(
        answer=rewritten,
        verified=False,
        action="paraphrased",
        citation_warning=(
            f"{len(failed)} quoted passage(s) could not be verified against the "
            f"retrieved text and were de-quoted as paraphrase: {preview}"
        ),
        checked_quotes=len(quotes),
        failed_quotes=failed,
    )

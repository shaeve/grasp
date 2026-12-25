"""Server-Sent Events framing for /chat/stream (Decision Ledger #8).

Pure and side-effect-light so it is unit-testable without FastAPI or Groq: the
functions here turn a token iterator (or a cached string) into the exact SSE
`data:` frames the endpoint writes. The endpoint in `main.py` supplies the token
iterator (live Groq stream or cache replay), measures TTFT, and wraps these in a
`StreamingResponse`.

Frame contract:
    token frame : data: {"token": "...", "done": false}\\n\\n
    final frame : data: {"done": true, "answer": "...", "citations": [...],
                          "confidence": <float>, "citation_warning": <str|null>,
                          "refused": false}\\n\\n
    refusal     : a single final frame carrying the refusal payload + done:true

Citation enforcement on the stream is *warn-only*: a token already sent cannot
be retracted, so the final frame reports `citation_warning` (computed from the
fully buffered answer) rather than rewriting the text the way /chat does.
"""

from __future__ import annotations

import json
import re
import time
from collections.abc import Callable, Iterable, Iterator
from typing import Any

# Replay a cached answer in small word-ish tokens so a cache hit still feels like
# a live stream. Splitting on this keeps the whitespace, so "".join(tokens) == text.
_TOKEN_SPLIT = re.compile(r"(\S+\s*)")


def sse(payload: dict[str, Any]) -> str:
    """Serialize one SSE `data:` frame (JSON body, blank-line terminated)."""
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


def token_frame(token: str) -> str:
    return sse({"token": token, "done": False})


def final_frame(
    answer: str,
    citations: list[dict[str, Any]],
    confidence: float,
    citation_warning: str | None,
) -> str:
    return sse(
        {
            "done": True,
            "answer": answer,
            "citations": citations,
            "confidence": confidence,
            "citation_warning": citation_warning,
            "refused": False,
        }
    )


def refusal_frame(refusal: dict[str, Any]) -> str:
    """Single terminating frame for the low-confidence refusal path."""
    return sse({**refusal, "done": True})


def stream_frames(
    tokens: Iterable[str],
    *,
    citations: list[dict[str, Any]],
    confidence: float,
    citation_checker: Callable[[str], str | None] | None = None,
    finalizer: Callable[[str], str] | None = None,
) -> Iterator[str]:
    """Yield a token frame per token, then one final frame.

    `citation_checker` receives the fully buffered RAW answer and returns a
    `citation_warning` (or None); it runs once, after the last token.
    `finalizer` (optional) rewrites the buffered answer for the final frame only
    — e.g. prose tidy-up — and runs AFTER the checker so verification still sees
    exactly what the model produced. Tokens stream raw; the client swaps in the
    final answer when the done frame arrives.
    """
    buffer: list[str] = []
    for tok in tokens:
        buffer.append(tok)
        yield token_frame(tok)
    full = "".join(buffer)
    warning = citation_checker(full) if citation_checker else None
    final_text = finalizer(full) if finalizer else full
    yield final_frame(final_text, citations, confidence, warning)


def replay_frames(
    text: str,
    *,
    citations: list[dict[str, Any]],
    confidence: float,
    citation_warning: str | None = None,
    tokens_per_sec: float = 30.0,
    sleep: Callable[[float], None] = time.sleep,
) -> Iterator[str]:
    """Replay a cached answer as a stream at ~`tokens_per_sec`.

    `sleep` is injectable so tests run instantly. Token splitting preserves
    whitespace, so the concatenation of the streamed tokens equals `text`.
    """
    delay = 1.0 / tokens_per_sec if tokens_per_sec > 0 else 0.0
    tokens = _TOKEN_SPLIT.findall(text) or ([text] if text else [])
    for i, tok in enumerate(tokens):
        if i and delay:
            sleep(delay)
        yield token_frame(tok)
    yield final_frame(text, citations, confidence, citation_warning)

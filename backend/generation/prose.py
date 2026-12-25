"""Light, deterministic prose normalization for professor answers.

The system prompt asks the model not to use em-dashes, and it mostly complies,
but LLMs slip them back in; the source book also uses U+2011 non-breaking
hyphens that read oddly and (on Windows) break the console logger. This folds
both out of the text shown to the user without depending on the model obeying:
em/en dashes used as clause separators become commas, and exotic hyphen/space
variants become plain ASCII.

Applied to the FINAL answer text only — never before citation verification —
so quotes are still checked against exactly what the model produced, and digit
ranges (``3-5``) are preserved as hyphens rather than turned into commas.
"""

from __future__ import annotations

import re

# An em/en dash standing between two digits is a numeric range: keep it a hyphen.
_RANGE_DASH = re.compile(r"(?<=\d)[\u2014\u2013](?=\d)")
# An em/en dash used as a clause separator: fold to a comma, eating stray spaces.
_SEP_DASH = re.compile(r"\s*[\u2014\u2013]\s*")


def tidy_prose(text: str) -> str:
    """Remove em/en dashes and exotic hyphens/spaces from answer text."""
    if not text:
        return text
    text = (
        text.replace("\u2011", "-")  # non-breaking hyphen
        .replace("\u2012", "-")  # figure dash
        .replace("\u2010", "-")  # unicode hyphen
        .replace("\u202f", " ")  # narrow no-break space
        .replace("\u00a0", " ")  # no-break space
    )
    text = _RANGE_DASH.sub("-", text)
    text = _SEP_DASH.sub(", ", text)
    return text

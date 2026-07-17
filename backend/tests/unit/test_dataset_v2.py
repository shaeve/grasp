"""Validate the v2 eval dataset: size, category distribution, verbatim evidence."""

import json
from collections import Counter
from pathlib import Path

from tests.eval.datasets.sample_book import build_book

DATA = Path(__file__).resolve().parents[1] / "eval" / "datasets" / "sample_book"


def _book_text() -> str:
    parts = [text for _h, paras in build_book.CHAPTERS for _s, text in paras]
    return " ".join(parts).lower()


def _load() -> list[dict]:
    lines = (DATA / "questions.jsonl").read_text(encoding="utf-8").splitlines()
    return [json.loads(ln) for ln in lines if ln.strip()]


def test_version_is_v2():
    assert (DATA / "VERSION").read_text(encoding="utf-8").strip() == "v2"


def test_size_and_category_distribution():
    qs = _load()
    assert len(qs) == 30
    cats = Counter(q["category"] for q in qs)
    assert cats == {
        "factual": 8, "paraphrased": 8, "multi_hop": 6,
        "distractor": 4, "out_of_scope": 4,
    }


def test_gold_evidence_verbatim_in_book_and_oos_empty():
    book = _book_text()
    for q in _load():
        if q["category"] == "out_of_scope":
            assert q["gold_evidence"] == []
            continue
        assert q["gold_evidence"], f"in-scope q{q['id']} has no gold evidence"
        for ev in q["gold_evidence"]:
            assert ev.lower() in book, f"evidence not in book: {ev!r} (q{q['id']})"

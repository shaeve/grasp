"""Unit tests for SSE framing of /chat/stream (Decision Ledger #8)."""

import json

from generation import streaming


def _parse(frame: str) -> dict:
    assert frame.startswith("data: ")
    assert frame.endswith("\n\n")
    return json.loads(frame[len("data: ") : -2])


def test_token_and_final_frame_shapes():
    tok = _parse(streaming.token_frame("hello"))
    assert tok == {"token": "hello", "done": False}
    fin = _parse(streaming.final_frame("hi", [{"chapter": 1}], 0.9, None))
    assert fin["done"] is True
    assert fin["answer"] == "hi"
    assert fin["citations"] == [{"chapter": 1}]
    assert fin["confidence"] == 0.9
    assert fin["citation_warning"] is None
    assert fin["refused"] is False


def test_stream_frames_ordering_and_final_contents():
    frames = list(
        streaming.stream_frames(
            ["The ", "trench ", "is deep."],
            citations=[{"chapter": 2}],
            confidence=0.87,
        )
    )
    parsed = [_parse(f) for f in frames]
    # 3 token frames, then exactly one final frame.
    assert [p.get("token") for p in parsed[:3]] == ["The ", "trench ", "is deep."]
    assert all(p["done"] is False for p in parsed[:3])
    assert parsed[-1]["done"] is True
    assert sum(1 for p in parsed if p["done"]) == 1
    assert parsed[-1]["answer"] == "The trench is deep."
    assert parsed[-1]["citations"] == [{"chapter": 2}]
    assert parsed[-1]["confidence"] == 0.87


def test_stream_frames_runs_citation_checker_on_full_answer():
    seen = {}

    def checker(full: str) -> str | None:
        seen["full"] = full
        return "warned" if "kraken" in full else None

    frames = list(
        streaming.stream_frames(
            ["the ", "kraken ", "appears"],
            citations=[],
            confidence=1.0,
            citation_checker=checker,
        )
    )
    assert seen["full"] == "the kraken appears"
    assert _parse(frames[-1])["citation_warning"] == "warned"


def test_refusal_frame_is_single_terminating_frame():
    refusal = {
        "answer": None,
        "refused": True,
        "reason": "insufficient_evidence",
        "confidence": 0.04,
        "retrieved": [],
        "citations": [],
        "citation_warning": None,
    }
    parsed = _parse(streaming.refusal_frame(refusal))
    assert parsed["done"] is True
    assert parsed["refused"] is True
    assert parsed["answer"] is None
    assert parsed["reason"] == "insufficient_evidence"


def test_replay_frames_reconstruct_text_and_emit_final():
    calls = []
    text = "A cached answer with several words."
    frames = list(
        streaming.replay_frames(
            text,
            citations=[{"chapter": 1}],
            confidence=1.0,
            citation_warning=None,
            tokens_per_sec=30.0,
            sleep=calls.append,  # capture sleeps instead of blocking
        )
    )
    parsed = [_parse(f) for f in frames]
    token_frames = [p for p in parsed if not p["done"]]
    reconstructed = "".join(p["token"] for p in token_frames)
    assert reconstructed == text
    assert parsed[-1]["done"] is True
    assert parsed[-1]["answer"] == text
    # Slept between tokens but not before the first.
    assert len(calls) == len(token_frames) - 1
    assert all(abs(c - 1 / 30.0) < 1e-9 for c in calls)


def test_replay_no_sleep_when_rate_zero():
    calls = []
    list(
        streaming.replay_frames(
            "two words", citations=[], confidence=1.0,
            tokens_per_sec=0.0, sleep=calls.append,
        )
    )
    assert calls == []

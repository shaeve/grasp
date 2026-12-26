"""Professor routes its model calls through the provider layer, not its own Groq."""
import professor as prof_mod


def test_answer_uses_llm_complete(monkeypatch):
    monkeypatch.setattr(prof_mod.llm, "complete", lambda messages, **k: "ANSWER")
    p = prof_mod.ProfessorService()
    text, cites, hist = p.answer(
        {"title": "B"}, [{"text": "x", "metadata": {"chapter_number": 1}}], "q", []
    )
    assert text == "ANSWER"
    assert len(hist) == 2  # user turn + assistant turn appended


def test_answer_degrades_on_error(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("no key")

    monkeypatch.setattr(prof_mod.llm, "complete", boom)
    p = prof_mod.ProfessorService()
    text, cites, hist = p.answer({"title": "B"}, [], "q", [])
    assert text.startswith("[") and hist == []  # bracketed fallback, history unchanged


def test_stream_tokens_uses_llm_stream(monkeypatch):
    monkeypatch.setattr(prof_mod.llm, "stream", lambda messages, **k: iter(["a", "b"]))
    p = prof_mod.ProfessorService()
    assert "".join(p.stream_tokens("SYS", [{"role": "user", "content": "u"}])) == "ab"


def test_stream_tokens_degrades_on_error(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("down")

    monkeypatch.setattr(prof_mod.llm, "stream", boom)
    p = prof_mod.ProfessorService()
    out = "".join(p.stream_tokens("SYS", [{"role": "user", "content": "u"}]))
    assert out.startswith("[")


def test_no_own_groq_client():
    p = prof_mod.ProfessorService()
    assert not hasattr(p, "client") or p.client is None


def test_suggest_starters_routes_through_llm(monkeypatch):
    monkeypatch.setattr(
        prof_mod.llm, "complete", lambda messages, **k: "What is X?\nWhy Y?\nHow Z?"
    )
    p = prof_mod.ProfessorService()
    qs = p.suggest_starters({"title": "B"}, [{"text": "c", "metadata": {}}])
    assert qs == ["What is X?", "Why Y?", "How Z?"]


def test_suggest_starters_falls_back_on_error(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("no key")

    monkeypatch.setattr(prof_mod.llm, "complete", boom)
    p = prof_mod.ProfessorService()
    qs = p.suggest_starters({"title": "B"}, [])
    assert len(qs) == 3 and all("?" in q for q in qs)  # static fallback

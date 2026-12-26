"""Unit tests for ProfessorService.stream_tokens over the provider layer.

stream_tokens now delegates to generation.llm.stream (provider chosen in
Settings); these drive it by monkeypatching that. None-skipping lives in the
adapters now, so it is covered in test_providers, not here. Frame-level
ordering is covered by test_streaming.py.
"""
import professor


def _service():
    return professor.ProfessorService()


def test_stream_tokens_passes_through_tokens(monkeypatch):
    monkeypatch.setattr(
        professor.llm, "stream", lambda messages, **k: iter(["The ", "trench ", "is deep."])
    )
    svc = _service()
    assert list(svc.stream_tokens("sys", [{"role": "user", "content": "q"}])) == [
        "The ",
        "trench ",
        "is deep.",
    ]


def test_stream_tokens_no_config_yields_settings_message(monkeypatch):
    def no_key(*a, **k):
        raise RuntimeError("No API key configured for this provider.")

    monkeypatch.setattr(professor.llm, "stream", no_key)
    svc = _service()
    out = list(svc.stream_tokens("sys", []))
    assert len(out) == 1 and "Settings" in out[0]


def test_stream_tokens_api_error_yields_single_error_token(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("boom")

    monkeypatch.setattr(professor.llm, "stream", boom)
    svc = _service()
    out = list(svc.stream_tokens("sys", []))
    assert len(out) == 1 and out[0].startswith("[") and "boom" in out[0]


def test_assemble_context_and_build_citations_shapes():
    svc = _service()
    chunks = [
        {"text": "alpha",
         "metadata": {"chapter_number": 1, "chapter_title": "A", "page_number": 3}},
        {"text": "beta",
         "metadata": {"chapter_number": 1, "chapter_title": "A", "page_number": 3}},
        {"text": "gamma",
         "metadata": {"chapter_number": 2, "chapter_title": "B", "page_number": 9}},
    ]
    system_prompt, messages, user_turn = svc.assemble_context(
        {"title": "T", "author": "Auth"}, chunks, "What is alpha?", []
    )
    assert "STUDENT QUESTION: What is alpha?" in user_turn
    assert messages[-1]["content"] == user_turn
    assert isinstance(system_prompt, str) and system_prompt
    # Citations dedupe on (chapter, page): 3 chunks -> 2 unique.
    citations = svc.build_citations(chunks)
    assert citations == [
        {"chapter": 1, "title": "A", "page": 3},
        {"chapter": 2, "title": "B", "page": 9},
    ]

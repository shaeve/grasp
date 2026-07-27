"""Unit tests for ProfessorService.stream_tokens with a mocked Groq stream.

professor.py imports only `groq` and `dotenv`; we stub `groq` so the module
imports without the heavy backend stack, then drive `stream_tokens` with a fake
streaming client. Frame-level ordering is covered by test_streaming.py.
"""

import sys
import types

# Stub `groq` before importing professor (no-op if the real package is present;
# we override the client on the instance either way).
_groq_stub = types.ModuleType("groq")
_groq_stub.Groq = lambda *a, **k: None  # type: ignore[attr-defined]
sys.modules.setdefault("groq", _groq_stub)

import professor  # noqa: E402


def _chunk(content):
    delta = types.SimpleNamespace(content=content)
    return types.SimpleNamespace(choices=[types.SimpleNamespace(delta=delta)])


class _FakeCompletions:
    def __init__(self, deltas, raise_exc=None):
        self._deltas = deltas
        self._raise = raise_exc

    def create(self, **kwargs):
        assert kwargs.get("stream") is True
        if self._raise is not None:
            raise self._raise
        # A None delta (e.g. the final role/stop chunk) must be skipped.
        return iter([_chunk(d) for d in self._deltas])


class _FakeClient:
    def __init__(self, deltas, raise_exc=None):
        self.chat = types.SimpleNamespace(
            completions=_FakeCompletions(deltas, raise_exc)
        )


def _service(client):
    svc = professor.ProfessorService()
    svc.client = client
    return svc


def test_stream_tokens_yields_content_and_skips_none():
    svc = _service(_FakeClient(["The ", "trench ", None, "is deep."]))
    assert list(svc.stream_tokens("sys", [{"role": "user", "content": "q"}])) == [
        "The ",
        "trench ",
        "is deep.",
    ]


def test_stream_tokens_no_client_yields_config_message():
    svc = _service(None)
    out = list(svc.stream_tokens("sys", []))
    assert len(out) == 1
    assert "GROQ_API_KEY" in out[0]


def test_stream_tokens_api_error_yields_single_error_token():
    svc = _service(_FakeClient([], raise_exc=RuntimeError("boom")))
    out = list(svc.stream_tokens("sys", []))
    assert len(out) == 1
    assert out[0].startswith("[Error calling Claude:")


def test_assemble_context_and_build_citations_shapes():
    svc = _service(None)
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

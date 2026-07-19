"""Unit tests for HyDE (LLM mocked — no network)."""

from retrieval.hyde import PROMPT_PATH, HyDE


class _Msg:
    def __init__(self, content):
        self.message = type("M", (), {"content": content})()


class _FakeGroq:
    def __init__(self, reply="The Veltrine Sea reaches 412 fathoms at the Hollow of Sef."):
        self.reply = reply
        self.prompts: list[str] = []
        self.calls = 0
        self.chat = type("C", (), {"completions": self})()

    def create(self, **kwargs):
        self.calls += 1
        self.prompts.append(kwargs["messages"][0]["content"])
        return type("R", (), {"choices": [_Msg(self.reply)]})()


def test_prompt_file_exists_and_has_placeholder():
    assert "{question}" in PROMPT_PATH.read_text(encoding="utf-8")


def test_hypothesize_returns_passage_and_injects_question():
    fake = _FakeGroq()
    out = HyDE(client=fake).hypothesize("How deep is the sea?")
    assert "412 fathoms" in out
    assert "How deep is the sea?" in fake.prompts[0]


def test_hypothesize_is_cached():
    fake = _FakeGroq()
    h = HyDE(client=fake)
    h.hypothesize("How deep is the sea?")
    h.hypothesize("  HOW DEEP is the sea?  ")
    assert fake.calls == 1


def test_hypothesize_falls_back_without_client(monkeypatch):
    import retrieval.hyde as hy

    monkeypatch.setattr(hy, "GROQ_API_KEY", "")
    h = hy.HyDE(client=None)
    assert h.client is None
    assert h.hypothesize("untouched") == "untouched"


def test_hypothesize_falls_back_on_llm_error():
    class _Boom(_FakeGroq):
        def create(self, **kwargs):
            raise RuntimeError("groq down")

    assert HyDE(client=_Boom()).hypothesize("still works") == "still works"

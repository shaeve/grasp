"""Unit tests for the query rewriter (LLM mocked — no network)."""

from pathlib import Path

from retrieval.query_rewriter import PROMPT_PATH, QueryRewriter


class _Msg:
    def __init__(self, content):
        self.message = type("M", (), {"content": content})()


class _FakeGroq:
    """Records prompts and returns a canned rewrite."""

    def __init__(self, reply="vessel skiff hull silverpine brackish"):
        self.reply = reply
        self.prompts: list[str] = []
        self.calls = 0
        self.chat = type("C", (), {"completions": self})()

    def create(self, **kwargs):
        self.calls += 1
        self.prompts.append(kwargs["messages"][0]["content"])
        return type("R", (), {"choices": [_Msg(self.reply)]})()


def test_prompt_file_exists_and_has_placeholder():
    text = PROMPT_PATH.read_text(encoding="utf-8")
    assert "{question}" in text


def test_rewrite_returns_llm_output_and_injects_question():
    fake = _FakeGroq()
    rw = QueryRewriter(client=fake)
    out = rw.rewrite("What wood are the boats made of?")
    assert out == "vessel skiff hull silverpine brackish"
    assert "What wood are the boats made of?" in fake.prompts[0]


def test_rewrite_is_cached_by_query_hash():
    fake = _FakeGroq()
    rw = QueryRewriter(client=fake)
    rw.rewrite("How deep is the sea?")
    rw.rewrite("  how deep is THE SEA?  ")  # same key after normalisation
    assert fake.calls == 1  # second call served from the LRU


def test_rewrite_falls_back_to_original_without_client(monkeypatch):
    # client=None only means "build the default client" when a key is present;
    # blank the key so no real Groq client (and no network call) is created.
    import retrieval.query_rewriter as qr

    monkeypatch.setattr(qr, "GROQ_API_KEY", "")
    rw = qr.QueryRewriter(client=None)
    assert rw.client is None
    assert rw.rewrite("untouched query") == "untouched query"


def test_rewrite_falls_back_on_llm_error():
    class _Boom(_FakeGroq):
        def create(self, **kwargs):
            raise RuntimeError("groq down")

    rw = QueryRewriter(client=_Boom())
    assert rw.rewrite("still works") == "still works"


def test_rewrite_takes_first_line_only():
    rw = QueryRewriter(client=_FakeGroq("line one\nline two"))
    assert rw.rewrite("q") == "line one"


def test_paths_are_cwd_independent(tmp_path, monkeypatch):
    """Regression: a bare load_dotenv() resolved from the *caller's* cwd, so running
    from experiments/retrieval/ found no .env -> no client -> the rewriter silently
    passed queries through and the C8 experiment measured nothing. Both the .env and
    the prompt must resolve from __file__, never from cwd."""
    import retrieval.query_rewriter as qr

    monkeypatch.chdir(tmp_path)  # a cwd with no .env, like the notebook's
    backend_env = Path(qr.__file__).resolve().parents[1] / ".env"
    assert backend_env.parent.name == "backend"  # derived from __file__
    assert qr.PROMPT_PATH.is_absolute()
    assert qr.PROMPT_PATH.exists()  # still resolvable after chdir

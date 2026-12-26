"""LLM settings storage + config resolution (no `main` import)."""
import generation.llm as llm
from stores.sqlite_store import SQLiteStore


def test_settings_roundtrip(tmp_path):
    s = SQLiteStore(db_path=tmp_path / "s.sqlite3")
    assert s.get_llm_settings() is None
    s.put_llm_settings("anthropic", "claude-sonnet-4.5", "sk-xyz", None)
    row = s.get_llm_settings()
    assert row["provider"] == "anthropic"
    assert row["model"] == "claude-sonnet-4.5"
    assert row["api_key"] == "sk-xyz"
    s.put_llm_settings("groq", "m2", "k2", "http://b")  # single-row upsert
    assert s.get_llm_settings()["provider"] == "groq"
    assert s.get_llm_settings()["base_url"] == "http://b"


def test_resolve_falls_back_to_env(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "envkey")
    monkeypatch.setenv("GROQ_MODEL", "envmodel")
    llm.set_settings_store(None)
    c = llm.resolve_llm_config()
    assert c["provider"] == "groq"
    assert c["api_key"] == "envkey"
    assert c["model"] == "envmodel"


def test_resolve_prefers_stored(tmp_path):
    s = SQLiteStore(db_path=tmp_path / "s.sqlite3")
    s.put_llm_settings("openai", "gpt-4o", "sk-o", None)
    llm.set_settings_store(s)
    try:
        c = llm.resolve_llm_config()
        assert c["provider"] == "openai"
        assert c["api_key"] == "sk-o"
        assert c["model"] == "gpt-4o"
    finally:
        llm.set_settings_store(None)  # reset global for other tests

"""Settings endpoints: GET (masked), PUT (keep key), test-connection."""
import os
import tempfile

_TMP = tempfile.mkdtemp(prefix="settings-endpoints-")
os.environ["CHROMA_PERSIST_DIR"] = _TMP
os.environ["STATE_DB_PATH"] = os.path.join(_TMP, "state.sqlite3")
os.environ["UPLOAD_DIR"] = os.path.join(_TMP, "uploads")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import main  # noqa: E402
from stores.sqlite_store import SQLiteStore  # noqa: E402


@pytest.fixture
def client(tmp_path, monkeypatch):
    store = SQLiteStore(tmp_path / "s.sqlite3")
    monkeypatch.setattr(main, "store", store)
    main.llm.set_settings_store(store)
    yield TestClient(main.app)
    main.llm.set_settings_store(None)


def test_get_defaults_and_lists_providers(client):
    r = client.get("/settings/llm").json()
    assert "api_key" not in r and "key" not in r
    assert r["key_set"] in (True, False)
    assert {p["id"] for p in r["providers"]} == {
        "groq", "openrouter", "openai", "anthropic", "gemini"
    }
    assert "anthropic" in r["models"]


def test_put_stores_and_masks_and_keeps_key(client):
    client.put(
        "/settings/llm",
        json={"provider": "openai", "model": "gpt-4o", "api_key": "sk-secret"},
    )
    r = client.get("/settings/llm").json()
    assert r["provider"] == "openai" and r["key_set"] is True
    assert r["key_masked"].endswith("cret")
    assert "sk-secret" not in str(r)
    # update without api_key keeps the stored one
    client.put("/settings/llm", json={"provider": "openai", "model": "gpt-4o-mini"})
    assert main.store.get_llm_settings()["api_key"] == "sk-secret"
    assert main.store.get_llm_settings()["model"] == "gpt-4o-mini"


def test_test_endpoint_reports(client, monkeypatch):
    monkeypatch.setattr(main.llm, "complete_once", lambda cfg, messages, **k: "pong")
    ok = client.post(
        "/settings/llm/test",
        json={"provider": "groq", "model": "m", "api_key": "k"},
    ).json()
    assert ok["ok"] is True

    def boom(*a, **k):
        raise RuntimeError("bad key")

    monkeypatch.setattr(main.llm, "complete_once", boom)
    bad = client.post(
        "/settings/llm/test",
        json={"provider": "groq", "model": "m", "api_key": "k"},
    ).json()
    assert bad["ok"] is False and "bad key" in bad["error"]


def test_test_endpoint_falls_back_to_stored_key(client, monkeypatch):
    client.put(
        "/settings/llm",
        json={"provider": "anthropic", "model": "c", "api_key": "stored-key"},
    )
    seen = {}
    monkeypatch.setattr(
        main.llm, "complete_once",
        lambda cfg, messages, **k: seen.update(cfg) or "pong",
    )
    # body omits api_key -> uses the stored one
    client.post("/settings/llm/test", json={"provider": "anthropic", "model": "c"})
    assert seen["api_key"] == "stored-key"

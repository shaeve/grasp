"""Pure provider helpers + registry shape (no SDK calls triggered)."""
from generation.providers import (
    PROVIDERS,
    _split_system,
    _to_gemini_contents,
    list_providers,
)


def test_split_system_pulls_leading_system():
    sys, rest = _split_system(
        [{"role": "system", "content": "S"}, {"role": "user", "content": "U"}]
    )
    assert sys == "S"
    assert rest == [{"role": "user", "content": "U"}]


def test_split_system_none_when_absent():
    sys, rest = _split_system([{"role": "user", "content": "U"}])
    assert sys is None
    assert rest == [{"role": "user", "content": "U"}]


def test_to_gemini_contents_maps_roles_and_drops_system():
    out = _to_gemini_contents(
        [
            {"role": "system", "content": "S"},
            {"role": "user", "content": "U"},
            {"role": "assistant", "content": "A"},
        ]
    )
    assert out == [
        {"role": "user", "parts": [{"text": "U"}]},
        {"role": "model", "parts": [{"text": "A"}]},
    ]


def test_registry_has_five_providers():
    ids = {p["id"] for p in list_providers()}
    assert ids == {"groq", "openrouter", "openai", "anthropic", "gemini"}
    for v in PROVIDERS.values():
        assert callable(v["complete"]) and callable(v["stream"])
        assert "label" in v


def test_openai_family_shares_adapter_with_distinct_base_urls():
    assert PROVIDERS["groq"]["complete"] is PROVIDERS["openai"]["complete"]
    assert PROVIDERS["groq"]["base_url"] and "groq" in PROVIDERS["groq"]["base_url"]
    assert PROVIDERS["openai"]["base_url"] is None

"""Unit tests for the disk-backed generation cache (Decision Ledger #9)."""

from generation import cache as cache_mod
from generation.cache import GenerationCache, cache_key, normalize_query


def _key(**over):
    base = dict(
        book_content_hash="bookhash",
        feature="chat",
        model="llama-3.3-70b-versatile",
        retrieval_config_hash="rc",
        prompt_content_hash="ph",
        query="What is backpropagation?",
    )
    base.update(over)
    return cache_key(**base)


def test_key_is_deterministic():
    assert _key() == _key()


def test_key_normalizes_query_case_and_whitespace():
    assert _key(query="what is   backpropagation?") == _key(
        query="  What is backpropagation? "
    )


def test_key_changes_when_any_component_changes():
    baseline = _key()
    for field, other in [
        ("book_content_hash", "other"),
        ("feature", "quiz"),
        ("model", "llama-3.1-8b"),
        ("retrieval_config_hash", "rc2"),
        ("prompt_content_hash", "ph2"),
        ("query", "what is a gradient?"),
    ]:
        assert _key(**{field: other}) != baseline, f"{field} did not affect key"


def test_normalize_query_does_not_strip_punctuation_or_reorder():
    # Conservative on purpose: only case + whitespace fold.
    assert normalize_query("A, B?") == "a, b?"
    assert normalize_query("b a") != normalize_query("a b")


def test_hash_config_is_order_independent():
    assert cache_mod.hash_config({"a": 1, "b": 2}) == cache_mod.hash_config(
        {"b": 2, "a": 1}
    )


def test_get_miss_then_set_then_hit(tmp_path):
    c = GenerationCache(directory=tmp_path / "gen", ttl_seconds=60)
    key = _key()
    assert c.get(key) is None
    payload = {"answer": "hi", "citations": [{"chapter": 1}], "confidence": 0.9}
    c.set(key, payload)
    assert c.get(key) == payload
    assert (c.hits, c.misses) == (1, 1)
    assert c.hit_rate == 0.5
    c.close()


def test_expired_entry_is_a_miss(tmp_path):
    c = GenerationCache(directory=tmp_path / "gen", ttl_seconds=0)  # already stale
    key = _key()
    c.set(key, {"answer": "x"})
    assert c.get(key) is None
    c.close()


def test_clear_and_reset_stats(tmp_path):
    c = GenerationCache(directory=tmp_path / "gen", ttl_seconds=60)
    c.set(_key(), {"answer": "x"})
    c.set(_key(query="another"), {"answer": "y"})
    assert c.clear() == 2
    c.get(_key())  # miss after clear
    assert c.misses == 1
    c.reset_stats()
    assert (c.hits, c.misses) == (0, 0)
    assert c.hit_rate == 0.0
    c.close()

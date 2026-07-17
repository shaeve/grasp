"""Unit tests for embedding query/passage instruction prefixes (Phase 3 #3)."""

import numpy as np

import embedding.registry as registry


def test_query_prefix_by_model():
    assert registry.query_prefix("BAAI/bge-large-en-v1.5").startswith("Represent")
    assert registry.query_prefix("intfloat/e5-large-v2") == "query: "
    assert registry.query_prefix("all-MiniLM-L6-v2") == ""  # MiniLM: no prefix


def test_passage_prefix_by_model():
    assert registry.passage_prefix("intfloat/e5-large-v2") == "passage: "
    assert registry.passage_prefix("BAAI/bge-large-en-v1.5") == ""  # BGE v1.5: query-only
    assert registry.passage_prefix("all-MiniLM-L6-v2") == ""


def test_encode_query_applies_prefix(monkeypatch):
    captured: dict[str, str] = {}

    class _Dummy:
        def encode(self, text, **kwargs):
            captured["text"] = text
            return np.array([0.1, 0.2, 0.3])

    monkeypatch.setattr(registry, "get_embedder", lambda name: _Dummy())
    out = registry.encode_query("BAAI/bge-large-en-v1.5", "how deep is the sea")
    assert captured["text"].startswith("Represent this sentence")
    assert captured["text"].endswith("how deep is the sea")
    assert out == [0.1, 0.2, 0.3]


def test_encode_passages_no_prefix_for_bge(monkeypatch):
    captured: dict[str, list[str]] = {}

    class _Dummy:
        def encode(self, texts, **kwargs):
            captured["texts"] = texts
            return np.array([[0.1, 0.2]])

    monkeypatch.setattr(registry, "get_embedder", lambda name: _Dummy())
    registry.encode_passages("BAAI/bge-large-en-v1.5", ["a passage"])
    assert captured["texts"] == ["a passage"]  # BGE: passages unprefixed

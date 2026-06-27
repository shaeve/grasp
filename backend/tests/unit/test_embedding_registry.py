"""Unit tests for the shared embedding registry.

Patches `SentenceTransformer` so the test never loads a real (heavy) model;
it only checks the caching contract: one instance per name, process-wide.
"""

from unittest.mock import patch

import embedding.registry as registry


def test_get_embedder_caches_one_instance_per_name():
    registry._CACHE.clear()
    constructed: list[str] = []

    class _DummyModel:
        def __init__(self, name: str):
            constructed.append(name)
            self.name = name

    with patch.object(registry, "SentenceTransformer", _DummyModel):
        a = registry.get_embedder("model-x")
        b = registry.get_embedder("model-x")
        c = registry.get_embedder("model-y")

    assert a is b  # same name -> same cached instance (one MiniLM in memory)
    assert a is not c  # different name -> different instance
    assert constructed == ["model-x", "model-y"]  # constructed once per name
    assert set(registry.loaded_model_names()) == {"model-x", "model-y"}

    registry._CACHE.clear()

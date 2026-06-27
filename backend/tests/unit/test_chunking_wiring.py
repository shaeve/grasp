"""Settings, the chunker factory, and IngestionServiceV2 chunker selection."""

from app.settings import Settings
from ingestion.chunking import get_chunker
from ingestion.chunking.fixed import FixedChunker
from ingestion.chunking.semantic import SemanticChunker
from ingestion.service import IngestionServiceV2


def test_settings_defaults():
    s = Settings()
    assert s.chunking_strategy == "semantic"
    assert (s.target_tokens, s.overlap_tokens, s.min_tokens) == (512, 64, 128)


def test_settings_env_override(monkeypatch):
    monkeypatch.setenv("ATB_CHUNKING_STRATEGY", "fixed")
    monkeypatch.setenv("ATB_TARGET_TOKENS", "256")
    s = Settings()
    assert s.chunking_strategy == "fixed"
    assert s.target_tokens == 256


def test_get_chunker_factory():
    assert isinstance(get_chunker("semantic"), SemanticChunker)
    assert isinstance(get_chunker("fixed"), FixedChunker)
    assert isinstance(get_chunker("nope"), FixedChunker)  # default -> fixed


def test_service_selects_chunker_from_settings():
    v2 = IngestionServiceV2.__new__(IngestionServiceV2)
    v2.settings = Settings(
        chunking_strategy="semantic", target_tokens=384, overlap_tokens=32, min_tokens=100
    )
    chunker, cfg = v2._select_chunker()
    assert isinstance(chunker, SemanticChunker)
    assert (cfg.target_tokens, cfg.overlap, cfg.min_tokens) == (384, 32, 100)

    v2.settings = Settings(chunking_strategy="fixed")
    assert isinstance(v2._select_chunker()[0], FixedChunker)

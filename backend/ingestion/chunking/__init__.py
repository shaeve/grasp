"""Chunking package: fixed (Phase 1 parity) + semantic (Phase 2) chunkers."""

from ingestion.chunking.base import Chunk, ChunkConfig, Chunker, count_tokens
from ingestion.chunking.fixed import FixedChunker


def get_chunker(strategy: str) -> Chunker:
    """Return the chunker for a strategy name ("semantic" | "fixed")."""
    if strategy == "semantic":
        from ingestion.chunking.semantic import SemanticChunker

        return SemanticChunker()
    return FixedChunker()


def chunk_doctree(
    tree, target_tokens: int = 512, overlap: int = 64
) -> list[Chunk]:
    """Back-compat shim for Phase 1 callers (delegates to FixedChunker)."""
    return FixedChunker().chunk(
        tree, ChunkConfig(target_tokens=target_tokens, overlap=overlap)
    )


__all__ = [
    "Chunk",
    "ChunkConfig",
    "Chunker",
    "FixedChunker",
    "chunk_doctree",
    "count_tokens",
    "get_chunker",
]

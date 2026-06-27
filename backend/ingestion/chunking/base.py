"""Chunker interface and shared chunk types (ARCHITECTURE.md §5 chunking/).

Phase 2 splits the single Phase 1 chunker into a package: a `Chunker` ABC plus
a `Chunk`/`ChunkConfig` pair shared by the `fixed` (Phase 1 parity) and
`semantic` (Phase 2) implementations.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field

import tiktoken

from ingestion.parsers.base import DocTree

ENCODER = tiktoken.get_encoding("cl100k_base")


def count_tokens(text: str) -> int:
    return len(ENCODER.encode(text))


@dataclass
class Chunk:
    text: str
    heading: str
    level: int
    section_path: list[str] = field(default_factory=list)
    page_start: int = 1
    page_end: int = 1
    token_count: int = 0
    strategy: str = "fixed"


@dataclass
class ChunkConfig:
    target_tokens: int = 512
    overlap: int = 64
    min_tokens: int = 128


class Chunker(ABC):
    """Turns a normalized DocTree into a list of Chunks."""

    name: str = "base"

    @abstractmethod
    def chunk(self, doc_tree: DocTree, config: ChunkConfig) -> list[Chunk]:
        raise NotImplementedError

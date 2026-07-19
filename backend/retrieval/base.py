"""Shared retrieval types (ARCHITECTURE.md §6.2)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Hit:
    """One retrieved chunk with the score from whichever stage produced it."""

    chunk_id: str
    text: str
    metadata: dict[str, Any] = field(default_factory=dict)
    score: float = 0.0

    def as_chunk(self) -> dict[str, Any]:
        """Legacy chunk shape consumed by professor/quiz/evaluator.

        Keeps `id`, `text` and `metadata` exactly as the Phase 1 `Retriever`
        returned them; `score` is additive.
        """
        return {
            "id": self.chunk_id,
            "text": self.text,
            "metadata": self.metadata,
            "score": self.score,
        }

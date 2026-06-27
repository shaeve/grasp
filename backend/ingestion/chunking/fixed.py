"""Section-bounded fixed-size chunker (Phase 1 behavior, moved here verbatim).

Kept for parity comparisons against the Phase 2 semantic chunker. Splits each
section's text into overlapping token windows, never crossing a section
boundary; every non-empty section yields at least one chunk.
"""

from __future__ import annotations

from ingestion.chunking.base import ENCODER, Chunk, ChunkConfig, Chunker
from ingestion.parsers.base import DocTree, walk


class FixedChunker(Chunker):
    name = "fixed"

    def chunk(self, doc_tree: DocTree, config: ChunkConfig) -> list[Chunk]:
        target = config.target_tokens
        overlap = config.overlap
        step = max(1, target - overlap)
        chunks: list[Chunk] = []
        for section, path in walk(doc_tree.sections):
            text = section.text.strip()
            if not text:
                continue
            tokens = ENCODER.encode(text)
            n = len(tokens)
            i = 0
            while i < n:
                window = tokens[i : i + target]
                # A pure-overlap tail is already covered by the previous window.
                if i > 0 and len(window) <= overlap:
                    break
                body = ENCODER.decode(window).strip()
                if body:
                    chunks.append(
                        Chunk(
                            text=body,
                            heading=section.heading,
                            level=section.level,
                            section_path=path,
                            page_start=section.page_start,
                            page_end=section.page_end,
                            token_count=len(window),
                            strategy="fixed",
                        )
                    )
                if i + target >= n:
                    break
                i += step
        return chunks

"""IngestionServiceV2 — orchestrates parse -> clean -> chunk -> embed -> store.

ARCHITECTURE.md Phase 1 item 13: this is the new pipeline placed behind
`/upload`. It reuses the legacy `IngestionService` for its Chroma client,
embedder, books.json bookkeeping, dedup helpers, and book-summary call, and on
ANY uncaught exception in the new pipeline it falls back to the legacy
`ingest()` so uploads never hard-fail. Every book meta is tagged with the
parser that produced it (`docling` / `pymupdf` / `txt` / `legacy`).
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

from app.settings import Settings, get_settings
from ingest import IngestionService
from ingestion.chunking import ChunkConfig, Chunker, get_chunker
from ingestion.cleaning import clean_doctree
from ingestion.metadata import (
    build_chapters,
    build_metadata,
    chapter_lookup,
    resolve_chapter,
)
from ingestion.parsers.base import DocTree, walk
from ingestion.parsers.fallback import PyMuPDFParser
from ingestion.parsers.txt import TxtParser
from monitoring.logging import get_logger
from retrieval.bm25 import BM25Index, BM25Store

log = get_logger("ingestion")

_EMBED_BATCH = 64


class IngestionServiceV2:
    def __init__(self, settings: Settings | None = None) -> None:
        # Reuse the legacy service for storage primitives + as the fallback path.
        self.legacy = IngestionService()
        self.settings = settings or get_settings()
        self.bm25_store = BM25Store()

    def _select_chunker(self) -> tuple[Chunker, ChunkConfig]:
        s = self.settings
        config = ChunkConfig(
            target_tokens=s.target_tokens,
            overlap=s.overlap_tokens,
            min_tokens=s.min_tokens,
        )
        return get_chunker(s.chunking_strategy), config

    # ---- delegated read API (so main.py can treat this as the service) -----
    def list_books(self) -> list[dict]:
        return self.legacy.list_books()

    def get_book(self, book_id: str) -> dict | None:
        return self.legacy.get_book(book_id)

    def delete_book(self, book_id: str) -> bool:
        """Remove a book's Chroma collection, BM25 blob, and metadata entry.

        Returns False if the book is unknown; True once removed. Notes/quiz rows
        live in the SQLite store and are cleaned up by the caller.
        """
        meta = self.legacy.books_meta.get(book_id)
        if not meta:
            return False
        collection = meta.get("collection", "")
        if collection:
            try:
                self.legacy.client.delete_collection(collection)
            except Exception as exc:  # already gone / never created
                log.info("delete.collection_miss", book_id=book_id, error=str(exc))
        self.bm25_store.delete(book_id)
        self.legacy.books_meta.pop(book_id, None)
        self.legacy._save_meta()
        log.info("delete.complete", book_id=book_id)
        return True

    # ---- parsing -----------------------------------------------------------
    def _parse(self, path: str, ext: str) -> tuple[str, DocTree]:
        if ext == ".txt":
            return "txt", TxtParser().parse(path)
        try:
            # Lazy import: keep app start-up light and let a docling import
            # failure degrade gracefully instead of breaking boot.
            from ingestion.parsers.docling import DoclingParser

            return "docling", DoclingParser().parse(path)
        except Exception as exc:
            if ext == ".pdf":
                log.info("parse.docling_failed", ext=ext, error=str(exc))
                return "pymupdf", PyMuPDFParser().parse(path)
            raise

    # ---- main entry --------------------------------------------------------
    def ingest(self, path: str, original_name: str = "") -> dict:
        legacy = self.legacy
        content_hash = legacy._file_sha256(path)
        existing = legacy._find_book_by_hash(content_hash)
        if existing and legacy._collection_exists(existing.get("collection", "")):
            log.info("ingest.dedup_hit", book_id=existing.get("book_id"))
            return existing
        try:
            return self._ingest_v2(path, original_name, content_hash)
        except Exception as exc:
            log.info("ingest.fallback_to_legacy", error=str(exc))
            meta = legacy.ingest(path, original_name=original_name)
            meta["parser"] = "legacy"
            legacy._save_meta()
            return meta

    def _ingest_v2(self, path: str, original_name: str, content_hash: str) -> dict:
        legacy = self.legacy
        ext = Path(path).suffix.lower()
        parser_name, tree = self._parse(path, ext)

        page_count = max((s.page_end for s, _ in walk(tree.sections)), default=1)
        clean_doctree(tree, page_count)
        chunker, config = self._select_chunker()
        chunks = chunker.chunk(tree, config)
        if not chunks:
            raise ValueError("no chunks produced from document")

        sample = " ".join(c.text for c in chunks[:8])[:15000]
        fallback_title = Path(original_name or path).stem
        book_summary = legacy._extract_book_summary(sample, fallback_title)
        book_title = book_summary["title"]
        slug = legacy._slug(book_title)
        book_id = hashlib.sha1(f"{book_title}|{path}".encode()).hexdigest()[:12]

        chapters = build_chapters(tree)
        if not chapters:
            chapters = [{"number": 1, "title": book_title, "page_start": 1}]
        lookup = chapter_lookup(tree)

        collection_name = f"book_{slug}_{book_id}"
        try:
            legacy.client.delete_collection(collection_name)
        except Exception:
            pass
        collection = legacy.client.create_collection(
            collection_name, metadata={"hnsw:space": "cosine"}
        )

        metadatas: list[dict[str, Any]] = []
        for i, chunk in enumerate(chunks):
            number, title = resolve_chapter(chunk.section_path, lookup)
            metadatas.append(
                build_metadata(
                    chunk,
                    doc_id=book_id,
                    book_title=book_title,
                    chapter_number=number,
                    chapter_title=title,
                    chunk_index=i,
                )
            )

        for start in range(0, len(chunks), _EMBED_BATCH):
            batch = chunks[start : start + _EMBED_BATCH]
            metas = metadatas[start : start + _EMBED_BATCH]
            texts = [c.text for c in batch]
            embeddings = legacy.embedder.encode(texts, show_progress_bar=False).tolist()
            collection.add(
                ids=[f"chunk_{m['chunk_index']}" for m in metas],
                embeddings=embeddings,
                documents=texts,
                metadatas=metas,
            )

        # Lexical index over the SAME chunks, rebuilt whenever Chroma is rebuilt
        # so the BM25 blob can never drift from the vector index (Phase 3 #4).
        self.bm25_store.put(
            book_id,
            BM25Index(
                chunk_ids=[f"chunk_{m['chunk_index']}" for m in metadatas],
                texts=[c.text for c in chunks],
                metadatas=metadatas,
            ),
        )

        meta = {
            "book_id": book_id,
            "collection": collection_name,
            "book_summary": book_summary,
            "chapters": chapters,
            "chunk_count": len(chunks),
            "page_count": page_count,
            "source_file": str(path),
            "content_hash": content_hash,
            "parser": parser_name,
            "chunking_strategy": chunker.name,
            "chunk_config": {
                "target_tokens": config.target_tokens,
                "overlap": config.overlap,
                "min_tokens": config.min_tokens,
            },
            "status": "ready",
        }
        legacy.books_meta[book_id] = meta
        legacy._save_meta()
        log.info(
            "ingest.complete", book_id=book_id, parser=parser_name, chunks=len(chunks)
        )
        return meta

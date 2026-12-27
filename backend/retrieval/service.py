"""RetrievalServiceV2 — the Phase 3 retrieval pipeline (ARCHITECTURE.md §6.2).

    query
      ├──▶ vector top-`fetch_per_branch`  (Chroma, optional chapter filter)
      └──▶ BM25   top-`fetch_per_branch`  (rank_bm25 over the same chunks)
                    │
                    ▼   RRF fusion (k=`rrf_k`) -> top-`rerank_pool` unique
                    ▼   cross-encoder rerank   -> top-`final_k`
                    ▼   optional MMR diversification (off by default)

It exposes the SAME methods as the Phase 1 `Retriever` (`query`,
`get_chapter_chunks`, `sample_chunks`) returning the same chunk dict shape, so
`/chat` and `/quiz/*` call sites are unchanged.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import chromadb
from chromadb.config import Settings as ChromaSettings

from app.settings import Settings, get_settings
from monitoring.logging import get_logger
from retrieval.base import Hit
from retrieval.bm25 import BM25Store
from retrieval.hybrid import fuse
from retrieval.mmr import mmr_diversify
from retrieval.rerank import CrossEncoderReranker
from retrieval.vector import VectorSearch, resolve_collection

log = get_logger("retrieval")

CHROMA_DIR = Path(os.getenv("CHROMA_PERSIST_DIR", "./chroma_data"))


class RetrievalServiceV2:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.client = chromadb.PersistentClient(
            path=str(CHROMA_DIR),
            settings=ChromaSettings(anonymized_telemetry=False),
        )
        self.vector = VectorSearch(self.settings.embedding_model)
        self.bm25_store = BM25Store()
        self.reranker = CrossEncoderReranker(self.settings.reranker_model)
        if self.settings.rerank_enabled:
            # Pay the ~2.3 GB cold start at boot, not on the first user request.
            self.reranker.load()

    # ---- retrieval ---------------------------------------------------------
    def query(
        self,
        book_id: str,
        query: str,
        k: int | None = None,
        chapter: int | None = None,
        use_mmr: bool | None = None,
        strategy: str | None = None,
        rerank: bool | None = None,
        rewrite: bool | None = None,
        hyde: bool | None = None,
    ) -> list[dict[str, Any]]:
        """Run the configured pipeline and return legacy-shaped chunk dicts.

        `strategy` / `rerank` / `use_mmr` / `rewrite` override settings per call —
        used by the experiment notebooks to compare configs on one live service.
        """
        from monitoring import metrics

        with metrics.observe("retrieval") as obs:
            results = self._query_impl(
                book_id, query, k=k, chapter=chapter, use_mmr=use_mmr,
                strategy=strategy, rerank=rerank, rewrite=rewrite, hyde=hyde,
            )
            obs.extra = {"n_chunks": len(results)}
            return results

    def _query_impl(
        self,
        book_id: str,
        query: str,
        k: int | None = None,
        chapter: int | None = None,
        use_mmr: bool | None = None,
        strategy: str | None = None,
        rerank: bool | None = None,
        rewrite: bool | None = None,
        hyde: bool | None = None,
    ) -> list[dict[str, Any]]:
        """The retrieval pipeline itself; `query` wraps this with observability."""
        s = self.settings
        final_k = k or s.final_k
        strategy = strategy or s.retrieval_strategy
        do_rerank = s.rerank_enabled if rerank is None else rerank
        do_mmr = s.mmr_enabled if use_mmr is None else use_mmr
        do_rewrite = s.query_rewriting_enabled if rewrite is None else rewrite
        do_hyde = s.hyde_enabled if hyde is None else hyde

        # Query transforms, applied in order: rewrite -> HyDE.
        #   search_query -> BM25 (lexical; a hypothetical passage is noise here)
        #   embed_query  -> vector branch
        #   original     -> cross-encoder (score against what the user asked)
        search_query = query
        if do_rewrite:
            from retrieval.query_rewriter import get_query_rewriter

            search_query = get_query_rewriter().rewrite(query)
        embed_query = search_query
        if do_hyde:
            from retrieval.hyde import get_hyde

            embed_query = get_hyde().hypothesize(search_query)

        collection = resolve_collection(self.client, book_id)
        if collection is None:
            return []
        where = {"chapter_number": {"$eq": int(chapter)}} if chapter else None

        vector_hits: list[Hit] = []
        bm25_hits: list[Hit] = []
        if strategy in ("vector", "hybrid"):
            vector_hits = self.vector.search(
                collection, embed_query, s.fetch_per_branch, where
            )
        if strategy in ("bm25", "hybrid"):
            index = self.bm25_store.get(book_id)
            if index is not None:
                bm25_hits = index.search(search_query, s.fetch_per_branch)
                if chapter is not None:
                    bm25_hits = [
                        h for h in bm25_hits
                        if int(h.metadata.get("chapter_number", -1)) == int(chapter)
                    ]

        if strategy == "hybrid":
            candidates = fuse(vector_hits, bm25_hits, s.rrf_k, s.rerank_pool)
        elif strategy == "bm25":
            candidates = bm25_hits[: s.rerank_pool]
        else:
            candidates = vector_hits[: s.rerank_pool]

        if do_rerank and candidates:
            results = self.reranker.rerank(query, candidates, final_k)
        else:
            results = candidates[:final_k]

        if do_mmr and len(results) > 1:
            results = mmr_diversify(
                query, results, s.embedding_model, final_k, s.mmr_lambda
            )
        return [h.as_chunk() for h in results]

    # ---- passthroughs used by /quiz and /suggest-questions -----------------
    def query_folder(
        self, book_ids: list[str], query: str, k: int | None = None
    ) -> list[dict[str, Any]]:
        """Query every member source and round-robin merge their hits.

        Each member's hybrid pipeline (rerank/MMR included) runs via `query`, so
        each list is already quality-ordered; interleaving one-per-source keeps
        every member represented in the folder-level context. Capped at `k`.
        """
        from monitoring import metrics

        with metrics.observe("retrieval") as obs:
            results = self._query_folder_impl(book_ids, query, k=k)
            obs.extra = {"n_chunks": len(results)}
            return results

    def _query_folder_impl(
        self, book_ids: list[str], query: str, k: int | None = None
    ) -> list[dict[str, Any]]:
        """Folder fan-out + round-robin merge; `query_folder` wraps this.

        Members run through `_query_impl` (not `query`) so a folder query records
        one retrieval event, not one per member.
        """
        final_k = k or self.settings.final_k
        if not book_ids:
            return []
        per_book = [self._query_impl(bid, query, k=final_k) for bid in book_ids]
        merged: list[dict[str, Any]] = []
        depth = 0
        while len(merged) < final_k and any(depth < len(p) for p in per_book):
            for p in per_book:
                if depth < len(p):
                    merged.append(p[depth])
                    if len(merged) >= final_k:
                        break
            depth += 1
        return merged

    def get_chapter_chunks(self, book_id: str, chapter: int) -> list[dict[str, Any]]:
        collection = resolve_collection(self.client, book_id)
        if collection is None:
            return []
        res = collection.get(
            where={"chapter_number": {"$eq": int(chapter)}},
            include=["documents", "metadatas"],
        )
        return self._as_chunks(res)

    def sample_chunks(self, book_id: str, n: int = 5) -> list[dict[str, Any]]:
        collection = resolve_collection(self.client, book_id)
        if collection is None:
            return []
        return self._as_chunks(collection.get(limit=n, include=["documents", "metadatas"]))

    @staticmethod
    def _as_chunks(res: dict[str, Any]) -> list[dict[str, Any]]:
        docs = res.get("documents") or []
        metas = res.get("metadatas") or []
        ids = res.get("ids") or []
        return [
            {"id": ids[i], "text": docs[i], "metadata": metas[i], "score": 0.0}
            for i in range(len(docs))
        ]

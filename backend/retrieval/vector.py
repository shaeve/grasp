"""Vector (Chroma) search — extracted from the Phase 1 `Retriever` query path.

Query embedding goes through `embedding.registry.encode_query`, so model-specific
instruction prefixes (BGE/E5) are applied automatically. Cosine ranking is
scale-invariant, so normalising the query does not change the ordering against
the passages already stored in Chroma.
"""

from __future__ import annotations

from typing import Any

from embedding.registry import encode_query
from retrieval.base import Hit


def resolve_collection(client: Any, book_id: str) -> Any | None:
    """Find the Chroma collection for a book (names end with the book_id)."""
    for c in client.list_collections():
        if c.name.endswith(book_id):
            return client.get_collection(c.name)
    return None


class VectorSearch:
    def __init__(self, model_name: str) -> None:
        self.model_name = model_name

    def search(
        self,
        collection: Any,
        query: str,
        top_n: int,
        where: dict[str, Any] | None = None,
    ) -> list[Hit]:
        """Top-n chunks by cosine similarity, newest-first by score."""
        embedding = encode_query(self.model_name, query)
        include = ["documents", "metadatas", "distances"]
        try:
            res = collection.query(
                query_embeddings=[embedding], n_results=top_n,
                where=where, include=include,
            )
        except Exception:
            # Chroma rejects some filter shapes; retry unfiltered (Phase 1 behavior).
            res = collection.query(
                query_embeddings=[embedding], n_results=top_n, include=include
            )
        ids = (res.get("ids") or [[]])[0]
        if not ids:
            return []
        docs = res["documents"][0]
        metas = res["metadatas"][0]
        dists = res["distances"][0]
        # Chroma cosine distance -> similarity score (higher is better).
        return [
            Hit(ids[i], docs[i], metas[i], 1.0 - float(dists[i]))
            for i in range(len(ids))
        ]

"""Phase 3 retrieval package: vector + BM25 + RRF + cross-encoder rerank.

Intentionally light: importing this package must not drag in Chroma or the
cross-encoder. Import `retrieval.service.RetrievalServiceV2` explicitly.
"""

from retrieval.base import Hit

__all__ = ["Hit"]

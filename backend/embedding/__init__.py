"""Shared embedding model registry (see ARCHITECTURE.md §3 item 1)."""

from embedding.registry import (
    encode_passages,
    encode_query,
    get_embedder,
    loaded_model_names,
    passage_prefix,
    query_prefix,
)

__all__ = [
    "encode_passages",
    "encode_query",
    "get_embedder",
    "loaded_model_names",
    "passage_prefix",
    "query_prefix",
]

"""Shared embedding model registry (see ARCHITECTURE.md §3 item 1)."""

from embedding.registry import get_embedder, loaded_model_names

__all__ = ["get_embedder", "loaded_model_names"]

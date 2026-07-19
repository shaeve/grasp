"""App settings (pydantic-settings). Reads `ATB_`-prefixed environment vars.

Phase 2 introduces chunker selection here so the ingestion pipeline and the eval
harness read the same knobs. The winning sweep config becomes the default in
Commit 5.
"""

from __future__ import annotations

from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ATB_", extra="ignore")

    chunking_strategy: Literal["fixed", "semantic"] = "semantic"
    target_tokens: int = 512
    overlap_tokens: int = 64
    min_tokens: int = 128

    # Embedding model (Phase 3 #3). BGE measured and rejected in Commit 4.
    embedding_model: str = "all-MiniLM-L6-v2"

    # --- retrieval pipeline (Phase 3 #4-#7) ---
    retrieval_strategy: Literal["vector", "bm25", "hybrid"] = "hybrid"
    rerank_enabled: bool = True
    reranker_model: str = "BAAI/bge-reranker-v2-m3"
    rrf_k: int = 60
    fetch_per_branch: int = 20
    rerank_pool: int = 30
    final_k: int = 5
    mmr_enabled: bool = False
    mmr_lambda: float = 0.7

    # Query transforms — defaults set by the Commit 8 / Commit 10 experiments.
    query_rewriting_enabled: bool = False
    hyde_enabled: bool = False


def get_settings() -> Settings:
    """Construct Settings (reads the current environment)."""
    return Settings()

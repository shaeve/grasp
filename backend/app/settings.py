"""App settings (pydantic-settings). Reads `ATB_`-prefixed environment vars.

Phase 2 introduces chunker selection here so the ingestion pipeline and the eval
harness read the same knobs. The winning sweep config becomes the default in
Commit 5.
"""

from __future__ import annotations

from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

CitationFailureMode = Literal["paraphrase", "refuse"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ATB_", extra="ignore")

    chunking_strategy: Literal["fixed", "semantic"] = "semantic"
    target_tokens: int = 512
    overlap_tokens: int = 64
    min_tokens: int = 128

    # Embedding model (Phase 3 #3). BGE measured and rejected in Commit 4.
    embedding_model: str = "all-MiniLM-L6-v2"

    # --- retrieval pipeline (Phase 3 #4-#7) ---
    # Hybrid retained as the best non-rerank config (MRR 0.9551 vs vector 0.9519
    # vs bm25 0.9500 at +9ms p50) but it did NOT clear Decision Ledger #4's 5pp
    # bar on this 7-chunk book — see the ledger for the honest numbers.
    retrieval_strategy: Literal["vector", "bm25", "hybrid"] = "hybrid"
    # Cross-encoder rerank measured and REJECTED (Decision Ledger #5): +0pp
    # Precision@5 (degenerate on a 7-chunk corpus), +4.49pp MRR (misses the 5pp
    # bar) at p50 42ms -> 12,406ms (295x). Code kept; off by default.
    rerank_enabled: bool = False
    reranker_model: str = "BAAI/bge-reranker-v2-m3"
    rrf_k: int = 60
    fetch_per_branch: int = 20
    rerank_pool: int = 30
    final_k: int = 5
    mmr_enabled: bool = False
    mmr_lambda: float = 0.7

    # Query rewriting measured and REJECTED (Decision Ledger #6): +0.0pp on every
    # category Recall@5, +0.64pp MRR, for +267ms p50 / +2286ms p95 (a 9x latency
    # increase for a rounding-error gain). Code kept; off by default.
    # --- generation (Phase 5) ---
    # Citation enforcement (#10): every quoted span in an answer must fuzzy-match
    # (rapidfuzz partial_ratio >= this) some retrieved chunk, else it is treated
    # as a hallucinated citation. Default action de-quotes it to paraphrase and
    # attaches a citation_warning; "refuse" routes to the refusal path instead.
    citation_check_enabled: bool = True
    citation_threshold: float = 90.0
    citation_on_failure: CitationFailureMode = "paraphrase"

    # Refusal on low confidence (#11): confidence is the top-1 RRF fusion score
    # normalised by 1/rrf_k. Below this, /chat returns a structured refusal
    # instead of an answer. Calibrated on the eval set in Phase 5 C6.
    refusal_enabled: bool = True
    min_confidence: float = 0.15

    # Cached responses are replayed to the streaming client at this rate so a
    # cache hit feels like a fresh stream rather than an instant dump (#8/#9).
    cache_replay_tokens_per_sec: float = 30.0
    generation_cache_enabled: bool = True

    query_rewriting_enabled: bool = False
    # HyDE: implemented, measured (+0.0pp paraphrased R@5, +0.0pp multi_hop R@5,
    # +1.61pp MRR, +3.85pp Recall@1, +2557ms p50 / +3884ms p95), did not clear the
    # (>=5pp category lift, <300ms added p50) threshold. Kept for reference.
    hyde_enabled: bool = False


def get_settings() -> Settings:
    """Construct Settings (reads the current environment)."""
    return Settings()

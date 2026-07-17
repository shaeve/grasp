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

    # Embedding model (Phase 3 #3). Switched to the sweep winner in Commit 4.
    embedding_model: str = "all-MiniLM-L6-v2"


def get_settings() -> Settings:
    """Construct Settings (reads the current environment)."""
    return Settings()

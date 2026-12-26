"""Single choke-point for all LLM calls.

Every feature (chat, quiz, notes) that needs a completion goes through
`complete()` here instead of touching the Groq client directly. That keeps the
provider/model behind one function, so a future multi-provider settings layer
(Groq / OpenRouter / OpenAI / Anthropic / Gemini, model + key from settings)
can be dropped in by swapping this one module — no feature code changes.

v1 wraps the Groq client with the free default model `openai/gpt-oss-120b`.
"""
from __future__ import annotations

import os
from typing import Any

from dotenv import load_dotenv
from groq import Groq

load_dotenv()

DEFAULT_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
_API_KEY = os.getenv("GROQ_API_KEY", "")

_client: Groq | None = None

# The settings store is injected by main at startup; when unset (e.g. tests, or
# before wiring) resolution falls back to the env Groq config so zero-config
# behaves exactly as before this feature.
_settings_store: Any | None = None


def set_settings_store(store: Any | None) -> None:
    """Point config resolution at a SQLiteStore (or None for env-only)."""
    global _settings_store
    _settings_store = store


def resolve_llm_config() -> dict[str, Any]:
    """Active {provider, model, api_key, base_url}: the stored row, else env Groq."""
    if _settings_store is not None:
        row = _settings_store.get_llm_settings()
        if row is not None:
            return row
    return {
        "provider": "groq",
        "model": os.getenv("GROQ_MODEL", DEFAULT_MODEL),
        "api_key": os.getenv("GROQ_API_KEY", ""),
        "base_url": None,
    }


def get_client() -> Groq | None:
    """Process-wide Groq client singleton, or None when no key is configured."""
    global _client
    if _client is None and _API_KEY:
        _client = Groq(api_key=_API_KEY)
    return _client


def complete(
    messages: list[dict[str, Any]],
    *,
    model: str | None = None,
    temperature: float = 0.3,
    max_tokens: int = 1500,
) -> str:
    """Return a completion for `messages`.

    Raises RuntimeError if no client is configured. Retries once on an API
    exception, then re-raises, so a caller gets either a string or a raised
    error (never a silent partial).
    """
    client = get_client()
    if client is None:
        raise RuntimeError(
            "No LLM client configured. Set GROQ_API_KEY in backend/.env"
        )
    mdl = model or DEFAULT_MODEL
    last_exc: Exception | None = None
    for _attempt in range(2):  # initial try + one retry
        try:
            resp = client.chat.completions.create(
                model=mdl,
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
            )
            return resp.choices[0].message.content
        except Exception as e:  # noqa: BLE001 - retry any transient API error
            last_exc = e
    assert last_exc is not None
    raise last_exc

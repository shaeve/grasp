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

load_dotenv()

DEFAULT_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")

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


def _adapter(cfg: dict[str, Any]) -> tuple[dict[str, Any], str | None]:
    """Return (provider_entry, base_url) for a config; raise on unknown provider.

    base_url is the config's override when set, else the provider's default.
    """
    from generation.providers import PROVIDERS

    entry = PROVIDERS.get(cfg["provider"])
    if entry is None:
        raise RuntimeError(f"Unknown LLM provider: {cfg['provider']!r}")
    base_url = cfg.get("base_url") or entry["base_url"]
    return entry, base_url


def complete_once(
    cfg: dict[str, Any],
    messages: list[dict[str, Any]],
    *,
    temperature: float = 0.3,
    max_tokens: int = 1500,
) -> str:
    """Blocking completion with an explicit config (bypasses resolution).

    Used by the settings test-connection path. Raises RuntimeError on an empty
    key or unknown provider; retries once on a transient API error then re-raises.
    """
    from monitoring import metrics

    with metrics.observe(
        "llm", provider=cfg.get("provider", ""), model=cfg.get("model", "")
    ) as obs:
        obs.prompt_tokens = metrics.estimate_messages_tokens(messages)
        if not cfg.get("api_key"):
            raise RuntimeError("No API key configured for this provider.")
        entry, base_url = _adapter(cfg)
        last_exc: Exception | None = None
        for _attempt in range(2):  # initial try + one retry
            try:
                out = entry["complete"](
                    messages, cfg["model"], cfg["api_key"], base_url,
                    temperature, max_tokens,
                )
                obs.completion_tokens = metrics.estimate_tokens(out)
                return out
            except Exception as e:  # noqa: BLE001 - retry any transient API error
                last_exc = e
        assert last_exc is not None
        raise last_exc


def complete(
    messages: list[dict[str, Any]],
    *,
    model: str | None = None,
    temperature: float = 0.3,
    max_tokens: int = 1500,
) -> str:
    """Return a completion for `messages` using the active provider config."""
    cfg = resolve_llm_config()
    if model:
        cfg = {**cfg, "model": model}
    return complete_once(cfg, messages, temperature=temperature, max_tokens=max_tokens)


def stream(
    messages: list[dict[str, Any]],
    *,
    model: str | None = None,
    temperature: float = 0.3,
    max_tokens: int = 1500,
) -> Any:
    """Yield completion tokens from the active provider (no retry mid-stream)."""
    from monitoring import metrics

    cfg = resolve_llm_config()
    if model:
        cfg = {**cfg, "model": model}
    with metrics.observe(
        "llm", provider=cfg.get("provider", ""), model=cfg.get("model", "")
    ) as obs:
        obs.prompt_tokens = metrics.estimate_messages_tokens(messages)
        if not cfg.get("api_key"):
            raise RuntimeError("No API key configured for this provider.")
        entry, base_url = _adapter(cfg)
        buf: list[str] = []
        for tok in entry["stream"](
            messages, cfg["model"], cfg["api_key"], base_url, temperature, max_tokens
        ):
            buf.append(tok)
            yield tok
        obs.completion_tokens = metrics.estimate_tokens("".join(buf))

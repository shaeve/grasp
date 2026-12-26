"""Per-provider LLM adapters behind one registry.

Each provider exposes a blocking `complete(...) -> str` and a streaming
`stream(...) -> Iterator[str]`, with the uniform signature
`(messages, model, api_key, base_url, temperature, max_tokens)`. `messages` is
an OpenAI-style list (a leading {"role":"system"} allowed); the Anthropic and
Gemini adapters translate it to their SDK shapes.

SDKs (`openai`, `anthropic`, `google-genai`) are imported lazily *inside* each
adapter so this module loads without them and a missing SDK only fails the
provider that needs it. The SDK calls themselves are smoke-verified, not unit
tested; the pure translation helpers and the registry are unit tested.
"""
from __future__ import annotations

from collections.abc import Iterator
from typing import Any

# Base URLs for the OpenAI-compatible providers (openai itself uses the default).
_GROQ_BASE = "https://api.groq.com/openai/v1"
_OPENROUTER_BASE = "https://openrouter.ai/api/v1"


# ---- message translation (pure) -------------------------------------------
def _split_system(messages: list[dict]) -> tuple[str | None, list[dict]]:
    """Lift a leading system message out; return (system_or_None, other_messages)."""
    system: str | None = None
    rest: list[dict] = []
    for m in messages:
        if m.get("role") == "system" and system is None and not rest:
            system = m.get("content", "")
        else:
            rest.append(m)
    return system, rest


def _to_gemini_contents(messages: list[dict]) -> list[dict]:
    """Map OpenAI-style messages to Gemini `contents` (system dropped; caller
    passes it as system_instruction). assistant->model, content->parts[text]."""
    contents: list[dict] = []
    for m in messages:
        role = m.get("role")
        if role == "system":
            continue
        contents.append(
            {
                "role": "model" if role == "assistant" else "user",
                "parts": [{"text": m.get("content", "")}],
            }
        )
    return contents


# ---- OpenAI-compatible adapter (Groq / OpenRouter / OpenAI) ----------------
def _openai_complete(
    messages: list[dict], model: str, api_key: str, base_url: str | None,
    temperature: float, max_tokens: int,
) -> str:
    from openai import OpenAI

    client = OpenAI(api_key=api_key, base_url=base_url)
    resp = client.chat.completions.create(
        model=model, messages=messages, temperature=temperature, max_tokens=max_tokens
    )
    return resp.choices[0].message.content or ""


def _openai_stream(
    messages: list[dict], model: str, api_key: str, base_url: str | None,
    temperature: float, max_tokens: int,
) -> Iterator[str]:
    from openai import OpenAI

    client = OpenAI(api_key=api_key, base_url=base_url)
    stream = client.chat.completions.create(
        model=model, messages=messages, temperature=temperature,
        max_tokens=max_tokens, stream=True,
    )
    for chunk in stream:
        delta = chunk.choices[0].delta.content
        if delta:
            yield delta


# ---- Anthropic adapter -----------------------------------------------------
def _anthropic_complete(
    messages: list[dict], model: str, api_key: str, base_url: str | None,
    temperature: float, max_tokens: int,
) -> str:
    import anthropic

    system, rest = _split_system(messages)
    client = anthropic.Anthropic(api_key=api_key)
    resp = client.messages.create(
        model=model, system=system or "", messages=rest,
        temperature=temperature, max_tokens=max_tokens,
    )
    return "".join(block.text for block in resp.content if getattr(block, "type", "") == "text")


def _anthropic_stream(
    messages: list[dict], model: str, api_key: str, base_url: str | None,
    temperature: float, max_tokens: int,
) -> Iterator[str]:
    import anthropic

    system, rest = _split_system(messages)
    client = anthropic.Anthropic(api_key=api_key)
    with client.messages.stream(
        model=model, system=system or "", messages=rest,
        temperature=temperature, max_tokens=max_tokens,
    ) as stream:
        for text in stream.text_stream:
            if text:
                yield text


# ---- Gemini adapter --------------------------------------------------------
def _gemini_complete(
    messages: list[dict], model: str, api_key: str, base_url: str | None,
    temperature: float, max_tokens: int,
) -> str:
    from google import genai
    from google.genai import types

    system, _ = _split_system(messages)
    client = genai.Client(api_key=api_key)
    resp = client.models.generate_content(
        model=model,
        contents=_to_gemini_contents(messages),
        config=types.GenerateContentConfig(
            system_instruction=system, temperature=temperature,
            max_output_tokens=max_tokens,
        ),
    )
    return resp.text or ""


def _gemini_stream(
    messages: list[dict], model: str, api_key: str, base_url: str | None,
    temperature: float, max_tokens: int,
) -> Iterator[str]:
    from google import genai
    from google.genai import types

    system, _ = _split_system(messages)
    client = genai.Client(api_key=api_key)
    for chunk in client.models.generate_content_stream(
        model=model,
        contents=_to_gemini_contents(messages),
        config=types.GenerateContentConfig(
            system_instruction=system, temperature=temperature,
            max_output_tokens=max_tokens,
        ),
    ):
        if chunk.text:
            yield chunk.text


# ---- registry --------------------------------------------------------------
PROVIDERS: dict[str, dict[str, Any]] = {
    "groq": {"label": "Groq", "base_url": _GROQ_BASE,
             "complete": _openai_complete, "stream": _openai_stream},
    "openrouter": {"label": "OpenRouter", "base_url": _OPENROUTER_BASE,
                   "complete": _openai_complete, "stream": _openai_stream},
    "openai": {"label": "ChatGPT (OpenAI)", "base_url": None,
               "complete": _openai_complete, "stream": _openai_stream},
    "anthropic": {"label": "Claude (Anthropic)", "base_url": None,
                  "complete": _anthropic_complete, "stream": _anthropic_stream},
    "gemini": {"label": "Gemini (Google)", "base_url": None,
               "complete": _gemini_complete, "stream": _gemini_stream},
}


def list_providers() -> list[dict[str, str]]:
    """[{id, label}] for the settings UI, in registry order."""
    return [{"id": pid, "label": v["label"]} for pid, v in PROVIDERS.items()]

# Multi-provider LLM settings (design)

The last roadmap item. Branch `grasp-settings`, off `phase5-generation`. Dark theme only.

## Intent / why

grasp is a free study app. Today every LLM call is hard-wired to the project owner's Groq account (`GROQ_API_KEY`, model `openai/gpt-oss-120b`). This feature lets each user **bring their own provider, model, and API key** — Groq, OpenRouter, ChatGPT (OpenAI), Claude (Anthropic), or Gemini (Google) — chosen from a settings screen in the app, so anyone can self-host grasp and run it on their own key and budget.

## Goals (v1)

- A **settings screen** to pick a **provider**, a **model** (curated list per provider + a free-text field for any model name), and paste an **API key**.
- The choice drives **every** LLM feature: notes, quiz, flashcards, mindmap, evaluator, folder notes, **and chat — both the blocking path and the live token stream** — plus folder chat.
- **Backend-stored** in the app's local SQLite; `complete()` and the new streaming equivalent read it per call.
- The key is **write-only from the UI**: after saving, the screen shows it masked (`sk-…1234`); the backend never returns the raw key.
- A **"Test connection"** button runs one tiny completion to confirm the key + model work before the user relies on them.
- **Zero-config fallback**: with no settings saved, the app uses the existing `.env` Groq key exactly as today — nothing breaks for the current setup.

## Non-goals / anti-goals

- **Anti-goal: compromising any existing behavior.** Every current feature keeps working; the free Groq default stays the zero-config path; the key never leaves the backend except to the chosen provider.
- Per-feature model override (one global provider+model in v1).
- Encrypting the key at rest — it sits in plaintext in the local single-user SQLite DB (documented; acceptable for a local self-hosted app, and the same trust level as the `.env` it replaces).
- Swapping the **embedding** model — embeddings stay local MiniLM; this feature is about *completions* only.
- Changing temperature / max_tokens from the UI (features set those per call).

## What I found (grounding)

- **The choke-point is real but partial.** `generation/llm.py::complete(messages, *, model, temperature, max_tokens) -> str` wraps Groq and is used by notes, quiz, flashcards, mindmap, evaluator, and folder notes. Swapping it covers those.
- **Chat bypasses the choke-point.** `professor.py` holds its *own* `Groq` client and calls it directly for both blocking `answer()` and streaming `stream_tokens()` (`stream=True`). Folder chat calls `professor.answer`. So the provider layer must serve **two shapes** — a blocking string and a token stream — and **professor must be refactored** onto it, or switching provider would leave chat stuck on Groq.
- **`app/settings.py` is static pipeline config** (pydantic-settings, `ATB_`-prefixed env: chunking, retrieval, citations). User-changeable provider settings are a different thing and live separately (runtime, SQLite-backed), not bolted onto this.
- **Three providers share one API shape.** Groq, OpenRouter, and OpenAI all speak the OpenAI Chat Completions API (the `openai` SDK with a per-provider `base_url`). Anthropic and Gemini need their own SDKs and a small message translation.

## Approaches

**Provider routing — A (chosen): a provider registry in the generation layer.** A dict maps each provider id to an adapter exposing a blocking `complete` and a streaming `stream`. One OpenAI-compatible adapter (configurable `base_url`) covers Groq/OpenRouter/OpenAI; an Anthropic adapter and a Gemini adapter cover the rest. `complete()` and a new `stream()` read the active settings and dispatch. Dependencies: `openai`, `anthropic`, `google-genai`. Minimal, explicit, keeps provider logic behind the one layer the app already funnels through. *(Rejected: `litellm` — one heavy, fast-moving dependency and a second abstraction over SDKs we'd otherwise not need.)*

**Key storage — backend-stored (chosen earlier).** Settings screen saves provider+model+key in local SQLite; the provider layer reads it. *(Rejected: browser-only — ships the key on every request; `.env`-only — not "settings in the app.")*

## How it works

### Backend

- **Provider layer** (`generation/providers.py` + extended `generation/llm.py`): `PROVIDERS` registry of adapters. Each adapter: `complete(messages, model, api_key, base_url, temperature, max_tokens) -> str` and `stream(...) -> Iterator[str]`. The OpenAI-compatible adapter is parameterized by `base_url`. The Anthropic/Gemini adapters translate the OpenAI-style `messages` (pull the `system` message out for Anthropic; map roles to `user`/`model` + `contents` for Gemini). `generation/llm.py` keeps `complete(messages, *, model=None, …) -> str` (signature unchanged, back-compatible) but now resolves the active provider/key and dispatches; adds `stream(messages, *, model=None, …) -> Iterator[str]`.
- **Client caching** keyed by `(provider, api_key, base_url)` so changing settings at runtime takes effect **without a restart** (the current single global client is replaced).
- **Settings resolution**: active config = the SQLite settings row if present, else the env fallback (`provider=groq`, `GROQ_API_KEY`, `GROQ_MODEL`). So zero-config behaves exactly as today.
- **Storage** (`SQLiteStore`): a single-row `llm_settings` table (`provider`, `model`, `api_key`, `base_url`, `updated_at`). `get_llm_settings()` (returns the row or None), `put_llm_settings(...)`. The raw key stays server-side.
- **Professor refactor**: `professor.answer` calls `generation.llm.complete`; `professor.stream_tokens` calls `generation.llm.stream`. The own-Groq-client is removed. The "[Groq API key not configured]" fallbacks become provider-neutral "[No LLM configured — set one in Settings]".
- **Endpoints**: `GET /settings/llm` → `{provider, model, key_set, key_masked, providers:[…], models:{provider:[…]}}` (never the raw key). `PUT /settings/llm` `{provider, model, api_key?, base_url?}` (omitted `api_key` keeps the stored one). `POST /settings/llm/test` → runs one tiny completion with the given/stored config → `{ok, error?}`.

### Frontend

- A **gear** on the Landing header opens a **Settings** modal (dark, on-theme): a **provider** dropdown; a **model** dropdown (curated per provider) with a "custom model" text field; an **API key** password field (write-only — shows `sk-…1234` when a key is stored, blank to keep it, typing replaces it); a **Test connection** button with a pass/fail line; **Save**. `api.js` gains `getLlmSettings` / `putLlmSettings` / `testLlmSettings`.
- Text sketch:

```
  grasp                                   [⚙ settings]
  ┌─ Settings ───────────────────────────────┐
  │ Provider  [ Claude (Anthropic) ▾ ]        │
  │ Model     [ claude-sonnet-4.5 ▾ ] or [___]│
  │ API key   [ ••••••••••1234 ]  (stored)    │
  │           [ Test connection ]  ✓ works    │
  │                         [ Cancel ] [ Save]│
  └───────────────────────────────────────────┘
```

## Review focus (for the plan)

1. **Zero-config unchanged** — no settings row + `GROQ_API_KEY` in env → every feature (chat stream included) behaves exactly as today.
2. **Provider actually switches everything** — after saving a non-Groq provider, chat (blocking **and** stream), notes, quiz, flashcards, mindmap, folder chat/notes all use it; nothing still calls Groq.
3. **Runtime switch, no restart** — changing the provider/key takes effect on the next request (client cache keyed by config, not a stale singleton).
4. **Key stays server-side** — `GET /settings/llm` never returns the raw key; only `key_set` + masked tail.
5. **Bad/missing key degrades cleanly** — a wrong key surfaces a clear error (and `test` reports it), never a crash or a silent empty answer.
6. **Message translation is valid** — Anthropic (system pulled out) and Gemini (roles → user/model, `contents`) adapters produce calls their SDKs accept, for both complete and stream.

## Build order (the plan will split these)

1. Provider adapters + registry (`complete` + `stream`, per-provider message translation), unit-tested with fake SDK clients.
2. LLM settings storage (SQLite) + resolution/fallback + client cache keyed by config.
3. Settings endpoints (GET/PUT/test).
4. Professor refactor onto `complete`/`stream` (chat blocking + streaming, folder chat).
5. Frontend Settings modal + api.
6. Dependencies (`openai`, `anthropic`, `google-genai`) + regression pass.

## Settled builder details (my calls)

- **Message shape is one OpenAI-style `messages` list** (a leading `{role:"system"}` allowed). The professor refactor folds its `system_prompt` into the list as the first `system` message before calling `complete`/`stream`; the Anthropic adapter lifts that `system` message into the SDK's top-level `system=` param, Gemini into `system_instruction`.
- **`POST /settings/llm/test`** accepts the same optional `{provider, model, api_key, base_url}` body as `PUT` and tests those if given, else the stored config — so a user can verify a key *before* saving it.
- **Single-row settings**: the `llm_settings` table holds one row (fixed key); `put_llm_settings` upserts it.

## What's left to the builder

Exact curated model lists per provider (a short sensible set each, e.g. Groq `openai/gpt-oss-120b`; OpenAI `gpt-4o`, `gpt-4o-mini`; Anthropic `claude-sonnet-4.5`, `claude-opus-4.1`; Gemini `gemini-2.0-flash`; OpenRouter a couple of popular ids) — the free-text field covers anything omitted. Provider base_urls. The gear/modal styling within the existing dark tokens.

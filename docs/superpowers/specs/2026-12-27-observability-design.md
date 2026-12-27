# Observability Layer Design (feature #7)

**Date:** 2026-12-27
**Status:** Awaiting sign-off
**Feature:** #7 of the "a b c all 3" track (eval+CI done as #6; Report is #8)

## Intent and the why

grasp makes LLM and retrieval calls on every chat, quiz, note, flashcard,
and mindmap. Today those calls are invisible after they happen: structlog
prints a line and it scrolls away. There is no way to answer "how slow is
chat?", "how many tokens did today cost?", "what is my cache hit rate?",
or "how often do calls fail?" without re-reading raw logs.

Observability closes that gap: capture a small, text-free record of every
LLM and retrieval operation at the choke-points, persist it, and surface it
as a dashboard the user can actually look at. This makes the app's behavior
legible to the person running it, which matters for a free, self-run study
assistant where the user is also the operator.

## Goals

- Record every LLM call (chat, quiz, notes, flashcards, mindmap, starters,
  summaries, settings test) with: timestamp, request id, feature, provider,
  model, latency, estimated prompt/completion tokens, estimated cost,
  status (ok/error), error type.
- Record every retrieval call with: timestamp, request id, feature,
  latency, number of chunks returned.
- Persist these in the existing SQLite database (one new `events` table).
- Expose two read endpoints: an aggregate summary and a recent-events list.
- Add a dark-theme "Insights" dashboard page in the frontend showing
  headline stats, per-feature breakdown, recent activity, and cache hit rate.
- Instrument only at the two existing choke-points
  (`generation/llm.py`, `retrieval/service.py`) so no feature code changes.

## Non-goals

- No external telemetry service (Langfuse, OTel, Prometheus). Fully local.
- No distributed tracing / span trees. Flat per-operation events only.
- No request/response **content** stored. Counts and metadata only.
- No alerting, retention policies, or background jobs. (A simple cap on
  rows is allowed; see Open decisions.)
- No change to the `complete()` / `stream()` / `query()` return contracts.

## Anti-goals (would make this a failure even if it "works")

- Instrumentation that can break or slow a user request. Recording is
  best-effort: any failure to record is swallowed and logged, never raised.
- Storing prompts, answers, book text, or any user content in the events
  table. That would leak study material into a metrics store.
- Exact-token accounting that forces changes through all five provider
  adapters. Estimates are acceptable and explicitly labeled as estimates.

## Constraints (Global)

- No em-dashes or en-dashes anywhere (UI copy, code comments, docs).
- Dark theme, consistent with existing frontend surfaces.
- Backend tests run with the root `.venv` pytest; TDD throughout.
- Frontend logic unit-tested with vitest (node env); components build +
  manual smoke, matching the project's existing test strategy.
- Recording must add negligible latency (one local SQLite insert per op).

## Approaches considered

**A. Self-hosted in-app telemetry (CHOSEN).** Capture at the choke-points,
persist to SQLite, expose endpoints, render an in-app dashboard. Free,
local, private, offline, and built like every other feature here.

**B. Langfuse.** Rich tracing UI but needs an account/key and sends data
off-machine (self-hosting means Docker + Postgres). Conflicts with the
free/local/private ethos. Rejected.

**C. OpenTelemetry + Prometheus/Grafana.** Standard but requires running
several extra services for a single-user app. Overkill. Rejected.

## How it works (the decided design)

### Capture points

1. **LLM** - wrap the body of `complete_once(cfg, messages, ...)` and
   `stream(...)` in `generation/llm.py`. Time the call with
   `time.perf_counter()`. On success record status `ok`; on exception
   record status `error` with the exception class name, then re-raise so
   behavior is unchanged. For `stream`, accumulate yielded text to estimate
   completion tokens and record once the generator is exhausted (or errors).

2. **Retrieval** - wrap `RetrievalServiceV2.query(...)` (and
   `query_folder`) the same way; record `kind='retrieval'` with the chunk
   count in `extra`.

### Feature attribution (zero route churn)

The request-id middleware already runs on every request. Extend it to also
bind the request's route path (e.g. `/chat`, `/quiz/generate`) into a
structlog contextvar `feature`. The recorder reads `feature` (and
`request_id`) from contextvars, so no route or engine code passes a feature
argument. Operations outside any request (none today) record
`feature='-'`.

### Token and cost estimation (non-invasive)

Adapters return only `str`, discarding provider `usage`. Rather than change
all five adapters, estimate at the `llm.py` layer where both the input
messages and the output string are in hand:

- `estimate_tokens(text) = ceil(len(text) / 4)` (a standard rough heuristic).
- prompt_tokens = estimate over the concatenated message contents.
- completion_tokens = estimate over the returned/streamed text.
- cost_usd = prompt_tokens/1e6 * in_rate + completion_tokens/1e6 * out_rate,
  from a small `PRICES` table keyed by model. Unknown or free models
  (the default Groq `openai/gpt-oss-120b`) map to rate 0, so cost is 0.

All token/cost figures are surfaced in the UI labeled "estimated".

### Persistence

New SQLite table (created idempotently alongside the others):

```
events(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts TEXT,            -- ISO 8601 UTC
  request_id TEXT,
  kind TEXT,          -- 'llm' | 'retrieval'
  feature TEXT,       -- route path, e.g. '/chat'
  provider TEXT,      -- llm only, else ''
  model TEXT,         -- llm only, else ''
  latency_ms INTEGER,
  prompt_tokens INTEGER,
  completion_tokens INTEGER,
  cost_usd REAL,
  status TEXT,        -- 'ok' | 'error'
  error TEXT,         -- exception class name or ''
  extra TEXT          -- small JSON, e.g. {"n_chunks": 6}
)
```

Store methods:
- `add_event(event: dict) -> None`
- `list_events(limit: int = 100) -> list[dict]` (newest first)
- `get_event_summary() -> dict` (SQL aggregates; see below)

A new `monitoring/metrics.py` holds `estimate_tokens`, the `PRICES` table,
`estimate_cost(model, pt, ct)`, and `record_event(...)` which assembles the
row (reading contextvars) and calls `store.add_event`, wrapped in
try/except so recording never breaks a request. The store is injected at
startup the same way `llm.set_settings_store` is.

### Endpoints

- `GET /observability/summary` -> totals and rollups:
  total calls, calls by kind, calls by feature, ok vs error counts and
  error rate, latency p50/p95 per kind, total estimated tokens and cost,
  cache hits/misses/hit_rate (read live from `generation.cache.get_cache()`),
  and the time span covered.
- `GET /observability/events?limit=N` -> recent events (default 100,
  capped at 500), newest first.

### Frontend dashboard

A new "Insights" page (dark theme), reachable from the landing/header:
- Headline stat cards: total calls, error rate, est. tokens, est. cost,
  cache hit rate, p95 latency.
- Per-feature table: calls, avg/p95 latency, errors.
- Recent activity list: last N events (time, feature, model, latency,
  status).
- Pure formatting/aggregation helpers live in `src/lib/observability.js`
  and are unit-tested with vitest; the page component is build + smoke
  verified.

## What is left to the builder

- Exact column ordering, index on `ts`, and whether to add a soft row cap.
- Precise p50/p95 SQL vs Python computation (either is fine; keep it tested).
- The dashboard's exact card layout and any minimal charts (bars are fine;
  reuse the existing chart approach if one exists, else simple divs).
- The `PRICES` table's initial entries (default 0 for the free model; add a
  couple of known paid rates as examples, clearly marked estimates).

## Review focus (inputs the tests must pin)

- A provider call that raises: event recorded with status `error` and the
  exception re-raised unchanged (request behavior preserved).
- A `record_event` that itself fails (e.g. store write error): swallowed,
  logged, request unaffected.
- Streaming path: completion-token estimate reflects the full streamed text,
  and an error mid-stream still records an event.
- Empty events table: summary returns well-formed zeros, not a crash.
- `limit` out of range on the events endpoint: clamped, not errored.

## Open decisions (builder's call unless you say otherwise)

- Row cap: keep all events, or trim to the most recent N (e.g. 10k) on
  insert. Default plan: keep all for now; trivial to add a cap later.
```

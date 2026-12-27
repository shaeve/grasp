# Observability Layer Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Capture a small, text-free record of every LLM and retrieval call at the existing choke-points, persist it in SQLite, and surface it on a dark-theme in-app "Insights" dashboard.

**Architecture:** A new `monitoring/metrics.py` holds pure estimators, a `PRICES` table, request contextvars, and an `observe(...)` context manager that records one event per operation (best-effort, never raises into the caller). The LLM choke-point (`generation/llm.py`) and retrieval choke-point (`retrieval/service.py`) wrap their bodies in `observe`. Events persist via a new `events` table on `SQLiteStore`. Two read endpoints expose a summary and recent events; a React modal renders them.

**Tech Stack:** Python/FastAPI, stdlib `sqlite3`, `contextvars`; React + Vite + Tailwind; pytest (backend), vitest (frontend).

**Spec:** docs/superpowers/specs/2026-12-27-observability-design.md

## Global Constraints

- No em-dashes or en-dashes anywhere (code, comments, UI copy, docs). Use `-`.
- Recording is best-effort: a failure to record is swallowed and logged, never raised into the request path. The caller's return value and exceptions are unchanged.
- No request/response content is stored: counts and metadata only.
- No change to the public return types of `complete()`, `complete_once()`, `stream()`, `query()`, `query_folder()`.
- Token and cost figures are estimates and are labeled "estimated" in the UI.
- Backend tests run with `/d/AskTheBook/.venv/Scripts/python.exe -m pytest` from `backend/`. Frontend logic is vitest-tested (node env); components are build + manual smoke.
- Dark theme, consistent with existing surfaces (SettingsModal is the reference).

## Review Focus

- A provider call that raises: an event is recorded with `status="error"` and the exception propagates unchanged (Task 4 tests).
- `record_event`/`observe` whose store write itself fails: swallowed and logged, the wrapped operation's result is unaffected (Task 2 tests).
- Streaming path: the completion-token estimate reflects the full streamed text, and a provider error mid-stream still records an event (Task 4 tests).
- Empty events table: `get_event_summary()` returns well-formed zeros, not a crash; the summary endpoint returns 200 (Tasks 1, 6 tests).
- `limit` out of range on `/observability/events`: clamped to [1, 500], not errored (Task 6 tests).

---

### Task 1: `events` table + store methods

**Files:**
- Modify: `backend/stores/sqlite_store.py`
- Test: `backend/tests/unit/test_events_store.py`

**Interfaces:**
- Consumes: nothing.
- Produces:
  - Event dict shape (also the `add_event` input): keys `ts` (ISO 8601 UTC str), `request_id` (str), `kind` (`"llm"`|`"retrieval"`), `feature` (str), `provider` (str), `model` (str), `latency_ms` (int), `prompt_tokens` (int), `completion_tokens` (int), `cost_usd` (float), `status` (`"ok"`|`"error"`), `error` (str), `extra` (dict, JSON-encoded in storage).
  - `SQLiteStore.add_event(event: dict) -> None`
  - `SQLiteStore.list_events(limit: int = 100) -> list[dict]` (newest first; `extra` decoded back to a dict)
  - `SQLiteStore.get_event_summary() -> dict` with keys: `total` (int), `by_kind` (dict kind->count), `ok` (int), `errors` (int), `error_rate` (float, 0.0 when total 0), `by_feature` (list of `{feature, count, errors, p50_ms, p95_ms}`), `latency_ms` (dict kind->`{p50, p95}`), `tokens` (`{prompt, completion, total}`), `cost_usd` (float), `span` (`{first, last}`, both None when empty).
  - Uses `from monitoring.metrics import percentile` (created in Task 2). To keep Task 1 self-contained, define a local `_percentile` helper in this task and in Task 2 replace it with an import of the shared `percentile`; or write `percentile` first. Builder's call; keep it tested either way.

- [ ] **Step 1: Write failing tests** in `test_events_store.py` using a temp DB path (`SQLiteStore(tmp_path/"s.sqlite3")`):
  - `test_add_and_list_events_newest_first`: add two events with different `ts`; `list_events()` returns both, newest first, `extra` as a dict.
  - `test_list_events_respects_limit`: add 3, `list_events(limit=2)` returns 2.
  - `test_summary_empty_is_zeros`: fresh store; `get_event_summary()` has `total==0`, `error_rate==0.0`, `span=={"first":None,"last":None}`, `tokens=={"prompt":0,"completion":0,"total":0}`.
  - `test_summary_aggregates`: add a mix of llm (ok + error) and retrieval events with known latencies/tokens; assert `total`, `by_kind`, `ok`, `errors`, `error_rate`, `tokens.total`, and that `by_feature` groups by feature with per-feature `errors` and percentiles present.
  - `test_summary_percentiles`: add llm events with latencies `[10,20,30,40,100]`; assert `latency_ms["llm"]["p50"]` and `["p95"]` match the chosen percentile definition.

- [ ] **Step 2: Run tests, verify they fail** — `/d/AskTheBook/.venv/Scripts/python.exe -m pytest tests/unit/test_events_store.py -v` from `backend/`. Expected: FAIL (no `add_event`).

- [ ] **Step 3: Implement.** Add an `events` table to `_init_db` (columns per the design: `id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, request_id TEXT, kind TEXT, feature TEXT, provider TEXT, model TEXT, latency_ms INTEGER, prompt_tokens INTEGER, completion_tokens INTEGER, cost_usd REAL, status TEXT, error TEXT, extra TEXT`) plus `CREATE INDEX IF NOT EXISTS idx_events_ts ON events(ts)`. Implement `add_event` (JSON-encode `extra`, default `{}`), `list_events` (ORDER BY id DESC LIMIT ?, decode `extra`), `get_event_summary` (one SELECT of the rows needed; compute percentiles in Python via the percentile helper). Follow the existing per-call-connection + `closing`/`conn` pattern.

- [ ] **Step 4: Run tests, verify pass.** Same command. Expected: PASS.

- [ ] **Step 5: Commit** — `git add stores/sqlite_store.py tests/unit/test_events_store.py && git commit -m "Observability Task 1: events table + store methods"`

---

### Task 2: `monitoring/metrics.py` (estimators, prices, contextvars, observe)

**Files:**
- Create: `backend/monitoring/metrics.py`
- Test: `backend/tests/unit/test_metrics.py`

**Interfaces:**
- Consumes: `SQLiteStore.add_event` (Task 1) via an injected store object (duck-typed; tests use a fake).
- Produces:
  - `estimate_tokens(text: str) -> int` = `ceil(len(text)/4)`, 0 for empty.
  - `estimate_messages_tokens(messages: list[dict]) -> int` (sum over `m.get("content","")`).
  - `PRICES: dict[str, tuple[float, float]]` (model -> (in_per_1M, out_per_1M)); default rate `(0.0, 0.0)` for the free Groq model and anything absent. Include 1-2 example paid rates commented as estimates.
  - `estimate_cost(model: str, prompt_tokens: int, completion_tokens: int) -> float`
  - `percentile(values: list[float], p: float) -> float` (p in [0,100]; empty -> 0.0; nearest-rank or linear, documented).
  - `set_metrics_store(store) -> None`
  - `bind_request(request_id: str, feature: str) -> None`, `clear_request() -> None` (set/reset two `ContextVar`s; defaults `request_id=""`, `feature="-"`).
  - `observe(kind: str, *, provider: str = "", model: str = "")` context manager yielding a mutable `Obs` with attributes `prompt_tokens: int`, `completion_tokens: int`, `extra: dict`. On exit it records one event (reading the contextvars, computing latency and cost), with `status="error"` + exception class name when the body raised (then re-raises), else `status="ok"`.

- [ ] **Step 1: Write failing tests** in `test_metrics.py`:
  - `test_estimate_tokens`: `estimate_tokens("")==0`, `estimate_tokens("a"*8)==2`.
  - `test_estimate_cost_free_default_zero`: unknown model -> 0.0; free model -> 0.0.
  - `test_estimate_cost_paid`: a model present in `PRICES` with known rates returns the expected float.
  - `test_percentile`: `percentile([10,20,30,40,100],50)` and `,95)` match the documented definition; `percentile([],50)==0.0`.
  - `test_observe_records_ok`: inject a fake store (collects dicts); `with observe("llm", provider="groq", model="m") as o: o.prompt_tokens=5; o.completion_tokens=7`; assert one event with `status=="ok"`, `kind=="llm"`, tokens set, `latency_ms>=0`, `cost_usd==0.0`, and `ts` an ISO string.
  - `test_observe_records_error_and_reraises`: body raises `ValueError`; assert the event has `status=="error"`, `error=="ValueError"`, and `pytest.raises(ValueError)`.
  - `test_observe_uses_contextvars`: `bind_request("rid","/chat")` then observe; event has `request_id=="rid"`, `feature=="/chat"`; after `clear_request()` a new observe has `feature=="-"`.
  - `test_record_failure_is_swallowed`: fake store whose `add_event` raises; `with observe("llm"): pass` does NOT raise; (optionally assert a log call).
  - `test_no_store_is_noop`: `set_metrics_store(None)`; observe does not raise.

- [ ] **Step 2: Run tests, verify they fail.** `... -m pytest tests/unit/test_metrics.py -v`. Expected: FAIL (module missing).

- [ ] **Step 3: Implement `monitoring/metrics.py`.** Module-level `_store=None`, two `ContextVar`s, `math.ceil`, `datetime.now(timezone.utc).isoformat()` for `ts`, `time.perf_counter()` for latency. `observe` is a `@contextmanager`; wrap the record in `try/except Exception` and log via `monitoring.logging.get_logger`. Re-raise body exceptions (record in a `finally` or in both `except` and `else`). If Task 1 left a local `_percentile`, switch it to import `percentile` from here.

- [ ] **Step 4: Run tests, verify pass.** Expected: PASS. Also run `tests/unit/test_events_store.py` if you changed its percentile import.

- [ ] **Step 5: Commit** — `git add monitoring/metrics.py tests/unit/test_metrics.py stores/sqlite_store.py && git commit -m "Observability Task 2: metrics module (estimators, prices, observe)"`

---

### Task 3: Middleware binds request id + feature into metrics contextvars

**Files:**
- Modify: `backend/monitoring/logging.py`
- Test: `backend/tests/unit/test_request_feature.py`

**Interfaces:**
- Consumes: `metrics.bind_request`, `metrics.clear_request` (Task 2).
- Produces: `RequestIdMiddleware` additionally calls `bind_request(request_id, request.url.path)` before `call_next` and `clear_request()` in `finally`. Existing structlog request-id binding and the `X-Request-ID` response header are unchanged.

- [ ] **Step 1: Write failing test** `test_request_feature.py` with FastAPI `TestClient`: mount a tiny app with `RequestIdMiddleware` and a route `/probe` that captures `metrics`'s current feature/request-id contextvars into a holder; assert after the call that the feature seen inside was `/probe` and request id non-empty. Also assert `clear_request` ran (feature back to `-` outside the request, e.g. via a second observe).

- [ ] **Step 2: Run test, verify it fails** — `... -m pytest tests/unit/test_request_feature.py -v`. Expected: FAIL.

- [ ] **Step 3: Implement** the two calls in `dispatch` (bind before try, clear in `finally`). Import `metrics` lazily or at module top (no cycle: metrics does not import logging at module load except inside `observe`'s error path via `get_logger`).

- [ ] **Step 4: Run test, verify pass.** Expected: PASS.

- [ ] **Step 5: Commit** — `git add monitoring/logging.py tests/unit/test_request_feature.py && git commit -m "Observability Task 3: bind request feature into metrics context"`

---

### Task 4: Instrument the LLM choke-point

**Files:**
- Modify: `backend/generation/llm.py`
- Test: `backend/tests/unit/test_llm_observability.py`

**Interfaces:**
- Consumes: `metrics.observe`, `metrics.estimate_tokens`, `metrics.estimate_messages_tokens` (Task 2).
- Produces: `complete_once` and `stream` wrap their bodies in `observe("llm", provider=cfg["provider"], model=cfg["model"])`, setting `obs.prompt_tokens` from the messages and `obs.completion_tokens` from the output text. Return types and raised exceptions are unchanged.

- [ ] **Step 1: Write failing tests** in `test_llm_observability.py`, following `test_llm_dispatch.py`'s fake-provider + `set_metrics_store(fake)` pattern:
  - `test_complete_once_records_ok`: fake provider returns `"OUT"`; after `complete_once(cfg, msgs)` the fake store has one `kind=="llm"`, `status=="ok"` event with `provider`/`model` from cfg, `prompt_tokens>0`, `completion_tokens==estimate_tokens("OUT")`.
  - `test_complete_once_records_error_and_reraises`: fake provider always raises; `pytest.raises` and the recorded event has `status=="error"` (one event for the call, after retries).
  - `test_empty_key_records_error`: `cfg` with blank key; `pytest.raises(RuntimeError)` and an `error` event recorded.
  - `test_stream_records_completion_tokens`: fake stream yields `"a","b"`; consume the generator fully; recorded event `completion_tokens==estimate_tokens("ab")`, `status=="ok"`.
  - `test_stream_error_mid_stream_records`: fake stream yields then raises; consuming raises and an event with `status=="error"` is recorded.

- [ ] **Step 2: Run tests, verify fail** — `... -m pytest tests/unit/test_llm_observability.py -v`. Expected: FAIL.

- [ ] **Step 3: Implement.** Wrap `complete_once` body in `observe(...)` (set `obs.prompt_tokens` first, set `obs.completion_tokens` on the successful branch before `return`). Wrap `stream` body in `with observe(...) as obs:` around the yield loop, buffering yielded text and setting `obs.completion_tokens` after the loop. Keep the empty-key `RuntimeError` and the retry loop intact (inside the `with`). Do not change signatures.

- [ ] **Step 4: Run tests, verify pass.** Then run the existing `tests/unit/test_llm.py tests/unit/test_llm_dispatch.py` to confirm no regression.

- [ ] **Step 5: Commit** — `git add generation/llm.py tests/unit/test_llm_observability.py && git commit -m "Observability Task 4: instrument LLM choke-point"`

---

### Task 5: Instrument the retrieval choke-point

**Files:**
- Modify: `backend/retrieval/service.py`
- Test: `backend/tests/unit/test_retrieval_observability.py`

**Interfaces:**
- Consumes: `metrics.observe` (Task 2).
- Produces: `RetrievalServiceV2.query` and `query_folder` keep their signatures and return values, but their work is wrapped in `observe("retrieval")` with `obs.extra = {"n_chunks": len(result)}`. Refactor: move each method's current body into a private `_query_impl(...)` / `_query_folder_impl(...)` with the same parameters, and make the public method `with observe("retrieval") as obs: result = self._query_impl(...); obs.extra = {"n_chunks": len(result)}; return result`.

- [ ] **Step 1: Write failing tests** in `test_retrieval_observability.py` using `RetrievalServiceV2.__new__(RetrievalServiceV2)` (no Chroma), `set_metrics_store(fake)`, and monkeypatching the instance's `_query_impl`:
  - `test_query_records_n_chunks`: `svc._query_impl = lambda **kw: [{}, {}, {}]`; call `svc.query(book_id="b", query="q")`; fake store has one `kind=="retrieval"`, `status=="ok"`, `extra["n_chunks"]==3` event.
  - `test_query_error_records_and_reraises`: `_query_impl` raises; `pytest.raises` and a `status=="error"` retrieval event recorded.
  - `test_query_folder_records`: analogous for `query_folder` via `_query_folder_impl`.

- [ ] **Step 2: Run tests, verify fail** — `... -m pytest tests/unit/test_retrieval_observability.py -v`. Expected: FAIL.

- [ ] **Step 3: Implement** the `_impl` extraction + `observe` wrap for both methods. Preserve exact parameter lists so callers in `main.py` are unaffected.

- [ ] **Step 4: Run tests, verify pass.** Then run `tests/unit/test_folders.py tests/unit/test_service.py` to confirm the retrieval refactor broke nothing.

- [ ] **Step 5: Commit** — `git add retrieval/service.py tests/unit/test_retrieval_observability.py && git commit -m "Observability Task 5: instrument retrieval choke-point"`

---

### Task 6: Endpoints + startup wiring

**Files:**
- Modify: `backend/main.py`
- Test: `backend/tests/unit/test_observability_endpoints.py`

**Interfaces:**
- Consumes: `store.get_event_summary`, `store.list_events` (Task 1); `metrics.set_metrics_store` (Task 2); `generation.cache.get_cache` (existing).
- Produces:
  - At startup, after `store = SQLiteStore()`: `metrics.set_metrics_store(store)` (next to the existing `llm.set_settings_store(store)`).
  - `GET /observability/summary` -> `store.get_event_summary()` merged with `"cache": {"hits", "misses", "hit_rate"}` read from `get_cache()`.
  - `GET /observability/events?limit=N` -> `{"events": store.list_events(limit)}`, `limit` clamped to `[1, 500]` (default 100).

- [ ] **Step 1: Write failing tests** in `test_observability_endpoints.py` with `TestClient(app)` (import `main`; it constructs a real store against the configured DB - use the app as-is and assert shape, or monkeypatch `main.store`/`main.metrics` to a fake/temp store for determinism; prefer monkeypatching `main.store` to a temp `SQLiteStore(tmp_path)` and `metrics.set_metrics_store` to it):
  - `test_summary_endpoint_empty`: GET `/observability/summary` -> 200, has `total`, `cache` keys.
  - `test_events_endpoint_clamps_limit`: GET `/observability/events?limit=9999` -> 200; call does not error (limit clamped). GET `?limit=0` -> 200 (clamped to 1).
  - `test_events_endpoint_returns_added`: add an event via the temp store, GET `/observability/events` -> contains it.

- [ ] **Step 2: Run tests, verify fail** — `... -m pytest tests/unit/test_observability_endpoints.py -v`. Expected: FAIL.

- [ ] **Step 3: Implement** the startup wiring line and the two routes (place near the `/settings/llm` routes). Clamp limit with `max(1, min(500, limit))`.

- [ ] **Step 4: Run tests, verify pass.** Then run the whole backend unit suite: `... -m pytest tests/unit -q`. Expected: all green.

- [ ] **Step 5: Commit** — `git add main.py tests/unit/test_observability_endpoints.py && git commit -m "Observability Task 6: summary + events endpoints and wiring"`

---

### Task 7: Frontend observability logic lib

**Files:**
- Create: `frontend/src/lib/observability.js`
- Test: `frontend/src/lib/observability.test.js`

**Interfaces:**
- Consumes: the summary/events JSON shapes from Task 6.
- Produces (pure functions):
  - `formatMs(ms) -> string` (e.g. `"820 ms"`, `"1.2 s"` over 1000).
  - `formatTokens(n) -> string` (thousands separators; `"1,234"`).
  - `formatCost(usd) -> string` (`"$0.00"`; free -> `"$0.00"`).
  - `formatPct(frac) -> string` (0.5 -> `"50%"`).
  - `headlineCards(summary) -> [{label, value}]` building the card list (total calls, error rate, est. tokens, est. cost, cache hit rate, p95 latency) defensively (missing fields -> sensible zeros).
  - `featureRows(summary) -> array` (pass-through/sorted by count desc).

- [ ] **Step 1: Write failing tests** `observability.test.js` (vitest): one per formatter (including the 1000 ms boundary and the free `$0.00` case), `headlineCards` on a full summary returns the 6 expected labels with formatted values, and `headlineCards({})` does not throw and yields zeros.

- [ ] **Step 2: Run tests, verify fail** — from `frontend/`: `npm test -- src/lib/observability.test.js`. Expected: FAIL.

- [ ] **Step 3: Implement** `observability.js` with the pure helpers. No em/en dashes in any string.

- [ ] **Step 4: Run tests, verify pass.** Then run the full frontend suite `npm test` to confirm no regression.

- [ ] **Step 5: Commit** — `git add src/lib/observability.js src/lib/observability.test.js && git commit -m "Observability Task 7: frontend formatting/aggregation lib"`

---

### Task 8: Insights modal + api + nav

**Files:**
- Create: `frontend/src/components/InsightsModal.jsx`
- Modify: `frontend/src/api.js`, `frontend/src/components/Landing.jsx`

**Interfaces:**
- Consumes: Task 7 helpers; Task 6 endpoints.
- Produces:
  - `api.js`: `getObservabilitySummary = () => jsonFetch('/observability/summary')` and `getObservabilityEvents = (limit = 100) => jsonFetch('/observability/events?limit=' + limit)`.
  - `InsightsModal.jsx`: a dark-theme modal (mirroring `SettingsModal.jsx`) that fetches both on mount, renders the headline cards, the per-feature table, and a recent-activity list; shows a loading and an error state. Props: `{ onClose }`.
  - `Landing.jsx`: a button next to the existing `⚙` that sets `showInsights` state and renders `<InsightsModal onClose=... />`.

- [ ] **Step 1: Implement** the api functions, the modal, and the Landing button/state. This task is UI; it is verified by build + smoke rather than unit tests (matching the project's strategy for components). Keep all copy free of em/en dashes.

- [ ] **Step 2: Build check** — from `frontend/`: `npm run build`. Expected: build succeeds with no errors.

- [ ] **Step 3: Frontend suite** — `npm test`. Expected: still green (no logic regressions).

- [ ] **Step 4: Commit** — `git add src/components/InsightsModal.jsx src/api.js src/components/Landing.jsx && git commit -m "Observability Task 8: Insights dashboard modal + nav"`

---

## Final Verification

- [ ] Backend: from `backend/`, `/d/AskTheBook/.venv/Scripts/python.exe -m pytest tests/unit -q` is fully green.
- [ ] Frontend: from `frontend/`, `npm test` green and `npm run build` succeeds.
- [ ] Grep the diff for em/en dashes (`—`, `–`): none present.
- [ ] Manual smoke (optional, note in report if skipped): start backend + frontend, run a chat, open Insights, confirm the call shows up with latency and the cache hit rate renders.

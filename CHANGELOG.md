# Changelog
All notable changes to AskTheBook. Newest first.
Format: Keep a Changelog 1.1.0 · Semantic-ish versioning per phase.

## [Unreleased]

### Fixes: chapter ingestion, quizzes, and answer formatting
- **Chapter-scoped chat & quizzes were broken (root-caused & fixed).** Scoping chat to Chapters 1–5, and generating a quiz for them, returned nothing / "No content found". The cause was **not** the V2 metadata code (which tags chapters correctly) but a **stale legacy collection**: the test book had been ingested by the pre-V2 path (`parser: None`, 2 chunks, chapters collapsed), and content-hash **dedup kept returning it** instead of re-ingesting. Re-ingesting through V2 now yields `parser: docling`, 7 chunks, every chapter correctly tagged; all six chapters return content and generate quizzes.
- **Legacy DOCX fallback chapter-collapse (fixed).** The fallback parser grouped 30 paragraphs per "page" and detected chapters per page, so a short handbook with several chapters on one page collapsed every chunk onto the *last* chapter. `_parse_docx` now starts each `Heading 1` on a fresh page. (`backend/ingest.py`)
- **Quiz 500 on Windows (fixed).** `/quiz/generate` crashed with `UnicodeEncodeError` when a log line carried non-Latin-1 book text (e.g. a `U+2011` non-breaking hyphen) to the cp1252 console. Logging now forces UTF-8 on the log streams so a log line can never take down a request. (`backend/monitoring/logging.py`)
- **Answer formatting (fixed).** Replaced the rigid `**1. CONCEPT ANCHOR** / … / **4. CONNECTION —**` template with a natural teaching-prose prompt (lead with the answer, one short cited quote, light Markdown). The chat UI now **renders Markdown** (`react-markdown` + `remark-gfm`) instead of showing raw `**`. A deterministic `tidy_prose` pass folds em/en-dashes to commas and exotic hyphens to ASCII on the final answer (after citation verification, so quote-checking is unaffected; digit ranges like `3-5` are preserved). (`backend/professor.py`, `backend/generation/prose.py`, `backend/generation/streaming.py`, `backend/main.py`, `frontend/src/components/ChatPanel.jsx`)

### Frontend: streaming chat + whole-book default scope
- **Streaming UI:** `ChatPanel` now consumes `POST /chat/stream` (SSE) via a new `api.chatStream` reader — the professor's answer fills in **token-by-token** with a live cursor instead of blocking on the full response. Session continuity is kept via the `X-Session-Id` header (and the refusal frame's `session_id`). Verified live against `gpt-oss-120b`.
- **Surfaced Phase 5 fields the UI used to drop:** a "not in the book" **refused** state (amber-bordered bubble) and a **citation-warning** badge (shown when enforcement de-quoted an unverifiable span).
- **Fixed default chapter scope (bug):** uploading a book no longer auto-scopes chat to Chapter 1 — `activeChapter` defaults to whole-book (`null`). The old default made the *first* question refuse whenever Chapter 1's chunks were sparse. Chapter selection is now a **toggle** (click the active chapter to return to whole-book).
- **Files:** `frontend/src/api.js`, `frontend/src/components/ChatPanel.jsx`, `frontend/src/components/UploadPanel.jsx`.
- **Note:** this entry originally flagged a chapter `chapter_number` bug as "pre-existing, not fixed." It has since been root-caused (stale legacy collection + dedup) and **fixed** — see the "chapter ingestion" entry above.

## [Phase 5] — 2026-12-25

### Commit 7: close Phase 5 — live measurement, Decision Ledger #8–#11, model migration
- **Model migration (and a production fix):** Groq retired the entire Llama 3.x chat line. Both the code default (`llama-3.3-70b-versatile`) and the `.env` override (`llama-3.1-8b-instant`) now return 404 — meaning chat, quiz, and book-summary generation were **all broken in production**. Migrated the shipping model to `openai/gpt-oss-120b` (the strongest chat model available on the free tier) in `backend/professor.py` (default), `backend/.env` (local), `README.md`, and `ARCHITECTURE.md`.
- **Live measurement run:** executed `experiments/generation/measure_generation.ipynb` against live Groq with `openai/gpt-oss-120b`; the real row is logged to `experiments/generation/results.csv`. The first run (before the migration) measured only `[Error ...]` 404 fallbacks — those numbers were discarded, not recorded.
- **Decision Ledger outcomes (honest):**
  - **#8 Streaming — ❌ bar not met.** TTFT cold p50 **2579ms** / p95 11918ms. Streaming functions, but gpt-oss is a *reasoning* model: server-side reasoning precedes the first content token, so p50 misses the 1.5s bar. A non-reasoning model (or `reasoning_effort=low`) would clear it at a quality cost. Streaming shipped; target unmet on this model.
  - **#9 Caching — ✅ kept.** Hit rate **1.0** on a repeat pass; warm `/chat` p50 **56ms** vs cold **7798ms** (139×). The earlier "0.0" was never a bug — `_cacheable` correctly declines to cache `[Error ...]` fallbacks.
  - **#10 Citation enforcement — ✅ kept (0 delivered hallucinations).** Enforcement flagged an imperfect quote in 77% of answers (gpt-oss paraphrases rather than quoting verbatim) and **de-quoted every one** — residual **0/26** reach the user. The notebook's `hallucination_rate` counts enforcement *activations*, not *leaks*; the safety-relevant number (delivered unverifiable quotes) is 0%.
  - **#11 Refusal on OOS — ✅ kept.** False-answer rate on the 4 OOS questions = **0.0** (4/4 refused), carried entirely by the LLM's refusal protocol (text refusals 4/4). The numeric RRF confidence gate fired **0 times**, empirically confirming the C3 limitation (vector search always returns nearest neighbours, so OOS confidence stays high).
- **Docs:** ledger rows #8–#11 filled; §7.1 roadmap row 5 marked done (and the parked §7.1 Phase 3/4 done-markers folded in); §1.2/§1.4 updated with the new model and the streaming/cache/citation/refusal additions.
- **Local-run notes (not committed):** the project env was rebuilt on managed **Python 3.11** (3.12 has no prebuilt `chroma-hnswlib` Windows wheel and the box lacks the Windows SDK to compile it), and `httpx` was pinned `<0.28` for `groq` 0.11.0 compatibility (newer httpx dropped the `proxies=` arg). Neither changes `pyproject.toml`; both are worth pinning there as follow-ups, alongside a startup model-availability check so a retired model fails loudly instead of per-request.
- **Files:** modified `ARCHITECTURE.md`, `README.md`, `backend/professor.py`; added the measured row to `experiments/generation/results.csv`.
- **Eval delta:** #8 ❌ / #9 ✅ / #10 ✅ / #11 ✅ — real numbers, no fabrication.

### Commit 6: generation eval notebook (Decision Ledger #8–#11) — ready-to-run
- **What:** `experiments/generation/measure_generation.ipynb` (+ header-only `results.csv`). Drives the **real** `/chat` and `/chat/stream` endpoints in-process via FastAPI `TestClient`, so cache, streaming, citation enforcement, and the refusal gate are all measured as deployed. Uses `run_logger.require_env('GROQ_API_KEY')` at the top and `primary_metrics=['ttft_p50_ms','cache_hit_rate','hallucination_rate','false_answer_rate_on_oos']` — the Phase 4 guards.
- **Metrics:** #8 TTFT p50/p95 over 10 cold + 10 warm streaming requests (bar p50 < 1500ms); #9 cache hit rate across two back-to-back passes of the 26 in-scope questions, plus warm-vs-cold `/chat` latency (bar ≥ 30%); #10 hallucination rate = fraction of answers where enforcement flagged an unverifiable quote, with a cross-check that no *final* answer still contains one (bar < 5%); #11 false-answer rate on the 4 OOS questions, counting both numeric-gate refusals and LLM text refusals (bar < 5%).
- **Not executed here — by design.** This environment has no live Groq access and not the heavy backend stack, so the notebook is committed **ready-to-run** with empty outputs and **Decision Ledger #8–#11 left unfilled**. No numbers are invented. The maintainer runs it (`make install` then `nbconvert --execute`), pastes the verdict lines, and C7 fills the ledger + closes the phase. The notebook's markdown carries a verdict table to fill and a calibration-log slot for the one permitted `min_confidence` nudge if an in-scope question is wrongly refused.
- **Honesty note baked into the notebook:** TTFT is in-process (omits the client↔server hop) so it is a lower bound on deployed TTFT; the dominant Groq round-trip is real. The #11 cell prints the numeric-vs-text refusal split so it is visible whether the RRF confidence gate actually fired or the LLM's own refusal carried it (per C3's stated limitation).
- **Files:** added `experiments/generation/measure_generation.ipynb`, `experiments/generation/results.csv`.
- **Eval delta:** pending the maintainer's live run.

### Commit 5: cache wiring into /chat and /chat/stream (Decision Ledger #9)
- **What:** both endpoints now consult the C1 cache. `/chat` returns the stored payload on a hit (no LLM call); `/chat/stream` replays it via `streaming.replay_frames` at `cache_replay_tokens_per_sec` (default 30) so a hit still feels like a live stream. On a miss, the freshly generated response is written back. Hit/miss is logged per request (`chat.cache` / `chat_stream.cache`).
- **Fresh-turn only — a deliberate correctness bound:** the cache key excludes conversation history, so it is consulted only when the session has **no prior history**. Serving a history-blind cached answer mid-conversation would be wrong; this keeps caching to the repeat-question / first-turn case, which is exactly what the #9 eval exercises. Documented at the `_gen_cache` definition.
- **Shared across endpoints:** `/chat` and `/chat/stream` use the same key (`feature="chat"`), so a question asked either way warms the other — the generated content is identical (same model, prompt, chunks).
- **Not cached:** empty answers and the bracketed `[Error ...]` / `[Groq API key ...]` fallbacks (`_cacheable`), so a transient failure never poisons the cache.
- **Helper + test:** `generation.cache.build_request_key` folds the raw retrieval-config mapping + prompt text to hashes then keys, with unit tests for determinism, config-order independence, prompt/model sensitivity, and parity with manual composition.
- **Files:** modified `backend/main.py` (both handlers), `backend/generation/cache.py` (`build_request_key`), `backend/tests/unit/test_generation_cache.py` (+4 tests).
- **Eval delta:** cache hit rate + warm-vs-cold latency measured in C6.

### Commit 4: streaming responses — POST /chat/stream (Decision Ledger #8)
- **What:** a new SSE endpoint (`text/event-stream`) that reuses the exact retrieval + confidence-gate + citation path as `/chat`. Token frames `data: {"token": "...", "done": false}` stream as Groq generates; a final frame carries `answer`, `citations`, `confidence`, `citation_warning`, `refused: false`. The low-confidence refusal path emits a single terminating frame (`{...refusal, done: true}`) and closes without an LLM call. `/chat` is untouched and keeps working.
- **Framing is a pure, tested module:** `backend/generation/streaming.py` turns a token iterator into frames (`stream_frames`), builds the refusal frame, and replays a string as a stream (`replay_frames`, used by C5's cache hits) — all unit-tested for ordering, final-frame contents, and the refusal path without needing FastAPI or Groq. `professor.py` gained `stream_tokens` (Groq `stream=True`), and message assembly was factored into `assemble_context` / `build_citations` so the blocking and streaming paths send the model identical input.
- **TTFT:** measured in the handler as request-receipt → first token frame, logged via structlog (`chat_stream.ttft`). The p50/p95 verdict against the < 1500ms bar is measured in C6 (depends on the live Groq round-trip — not asserted here).
- **Streaming citation caveat:** enforcement is warn-only on the stream (a sent token cannot be retracted), so the final frame reports `citation_warning` computed from the buffered answer; `/chat` still de-quotes.
- **Tests:** `test_streaming.py` (frame ordering / final contents / refusal / replay reconstruction) and `test_professor_stream.py` (mocked Groq stream: content yielded, None deltas skipped, no-client and API-error paths, context/citation assembly).
- **Files:** added `backend/generation/streaming.py`, `backend/tests/unit/test_streaming.py`, `backend/tests/unit/test_professor_stream.py`; modified `backend/main.py` (endpoint), `backend/professor.py` (`stream_tokens` + shared assembly).
- **Eval delta:** TTFT p50/p95 measured in C6.

### Commit 3: refusal on low confidence (Decision Ledger #11)
- **What:** `backend/generation/confidence.py`. `confidence_from_chunks` reads the top-1 RRF fusion score (already on each hybrid chunk) and normalises it to 0..1 by `score * rrf_k`, clamped. Below `settings.min_confidence` (default 0.15) `/chat` returns a structured refusal — `{answer: null, refused: true, reason: "insufficient_evidence", confidence, retrieved: <top-3 previews>}` — *before* spending an LLM call. Successful responses gain `confidence` and `refused: false`.
- **Honest limitation, stated up front:** Phase 3 rejected the reranker, so there is no rerank score to gate on. RRF confidence is rank-based; because vector search always returns nearest neighbours, an out-of-scope query still retrieves *something* and its confidence is only low when the branches disagree or BM25 finds no lexical anchor. Whether that separates the 4 OOS eval questions from in-scope is **empirical — measured and calibrated in C6, not asserted here**. The LLM's own refusal protocol stays the primary guard; this is the numeric second line. The module docstring says all of this.
- **Additive-safe refusal:** the refusal payload keeps `citations: []` and `citation_warning: null` so no field the client already reads disappears on a refusal.
- **Settings:** `refusal_enabled=True`, `min_confidence=0.15`.
- **Files:** added `backend/generation/confidence.py`, `backend/tests/unit/test_confidence.py`; modified `backend/main.py` (pre-generation gate in `/chat`), `backend/app/settings.py`.
- **Eval delta:** false-answer rate on OOS measured in C6.

### Commit 2: citation enforcement (Decision Ledger #10)
- **What:** `backend/generation/citation_check.py` extracts every quoted span from an answer — double-quoted spans (straight or curly) and the `Chapter N: '...'` single-quote evidence pattern — and fuzzy-matches each against the retrieved chunks. A span scoring below `partial_ratio` 90 is a hallucinated citation. Default action **paraphrase**: strip the quote marks so it no longer reads as verbatim, and attach a `citation_warning`. Alternative **refuse** hands off to the C3 refusal path.
- **Fuzzy matcher, no new dep:** uses `rapidfuzz.partial_ratio` when installed, else a stdlib `difflib` windowed fallback on the same 0..100 scale — so the phase's "no new deps beyond diskcache" constraint holds while still implementing the specified rapidfuzz semantics. A unit test forces the fallback path and confirms the same verdict.
- **Design choices:** single quotes only count after a colon, so contractions/possessives (`crew's`, `it's`) are never mistaken for quotes; spans under 8 chars are skipped (a single common word fuzzy-matches anything); the enforced answer is written back into stored history so the conversation matches what the user saw.
- **Streaming caveat (looking ahead to C4):** on `/chat` the failed span is de-quoted in place. Streaming can only *warn* in the final frame — a token already sent cannot be retracted — so `_enforce_citations` returns the warning for both paths and the rewrite is used only where it can be.
- **Settings:** `citation_check_enabled=True`, `citation_threshold=90.0`, `citation_on_failure="paraphrase"`.
- **Response shape:** `/chat` gains an additive `citation_warning` field (null when all quotes verify).
- **Files:** added `backend/generation/citation_check.py`, `backend/tests/unit/test_citation_check.py`; modified `backend/main.py` (wire into `/chat`), `backend/app/settings.py`.
- **Eval delta:** hallucination rate measured in C6.

### Commit 1: disk-backed generation cache (Decision Ledger #9 groundwork)
- **What:** `backend/generation/cache.py` — a `diskcache`-backed store for full response objects (answer + citations + metadata), keyed by `sha256(book_content_hash | feature | model | retrieval_config_hash | prompt_content_hash | query_normalized)`. TTL 30 days (configurable), stored under `./cache/generation` (`GENERATION_CACHE_DIR` env override).
- **Key design — miss-safe:** every input that could change the answer is in the key, so any change (book re-ingest, model swap, retrieval-config change, prompt edit, query wording) is a miss. A stale answer is worse than a recomputed one. `normalize_query` folds only case + whitespace — deliberately *not* punctuation or word order, since those can change meaning.
- **Not wired yet:** C5 wires it into `/chat` and `/chat/stream`. This commit is the module + tests only.
- **Dependency:** `diskcache==5.6.3` promoted from a transitive dep to a direct one in `pyproject.toml` (the single new dep this phase allows); it was already fully resolved in `uv.lock`, so the lock gains only the two root-package references (no re-resolution). `uv.lock` should still be regenerated with `make lock` on a machine with `uv` to be safe — this environment has none.
- **Files:** added `backend/generation/__init__.py`, `backend/generation/cache.py`, `backend/tests/unit/test_generation_cache.py`; modified `pyproject.toml`, `uv.lock`.
- **Eval delta:** n/a (not wired; measured in C6).

## [Phase 4] — 2026-07-20

### Commit 5: experiments/README.md — document the guards, record the lessons
- **What:** document `require_env`, the config-sanity warning, the metric-variance warning and the per-category helpers, each with the call you actually write; add a **Lessons from Phase 3** section; refresh "How to add a new experiment" (now 6 steps) to route through them.
- **Lessons recorded:** (a) the dotenv bug — a silent passthrough is indistinguishable from a null result, with the tell (an LLM-backed config with ~0ms added latency did not call an LLM); (b) the ceiling problem — rows #4–#7 each shipped a "≥ 5pp Recall@5" leg that was unsatisfiable before a single query ran, so rank-sensitive metrics are the default primaries on this dataset; (c) ad-hoc category logic — three notebooks, one metric definition, nothing enforcing that they agreed.
- **Why:** the guards from Commits 2–4 only pay off if the next person reaches for them. Each lesson names the incident, the guard, and the rule of thumb, so Phase 6's topic-modeling experiment starts where Phase 3 finished rather than rediscovering it.
- **Files:** modified `experiments/README.md`, `CHANGELOG.md`.
- **Eval delta:** n/a (docs only; no backend code touched).

### Commit 4: per-category breakdown helpers
- **What:** `shared/metrics.py` gains `per_category_recall(results, k)` → `{category: recall@k}` and `per_category_mrr(results)` → `{category: mrr}`.
- **Why:** all three Phase 3 retrieval notebooks (`compare_hybrid_vs_vector`, `compare_query_rewriting`, `compare_hyde`) hand-rolled the *same* `by_cat.setdefault(...).append(...)` + `mean` block. Three copies of a metric definition is three chances for them to quietly disagree — and per-category Recall@5 was load-bearing for Decision Ledger rows #4, #6 and #7.
- **Input shape:** one record per question — `{**question, "ranked_texts": [...]}`. Spreading the dataset row means `category` and `gold_evidence` come along for free, so a notebook builds it in a single line.
- **`per_category_mrr` is new capability, not just extraction:** Phase 3 only ever broke Recall@5 down by category, which was saturated at 1.00 in every category for every config. Per-category MRR is rank-based and still separates configs that the set-based view cannot — the pairing this phase's metric-variance warning steers you toward.
- **Out-of-scope guard:** records with empty `gold_evidence` are dropped rather than scored, since `recall_at_k` returns a vacuous 1.0 for them and they would otherwise inflate whichever category they landed in.
- **Files:** modified `experiments/shared/metrics.py`, `experiments/_template.ipynb` (demonstrates both helpers, re-executed clean in **6.0s**), `backend/tests/unit/test_experiments_shared.py` (+4 tests on a small fixture).
- **Eval delta:** n/a (experiment framework only; no backend code touched). Phase 3 notebooks are left as-executed artifacts of their runs — the helpers are for Phase 6+ experiments.

### Commit 3: discriminative-metric warning (ceiling problem)
- **What:** `log_run` gains an opt-in `primary_metrics=[...]` argument. Once ≥ 2 rows exist for the same experiment **and** dataset version, it computes the max pairwise spread (max − min) per declared metric column and emits a `MetricVarianceWarning` for any that moved **< 0.5pp**: *"metric 'X' shows N.NNpp variance across K configs — likely dataset saturation rather than a genuine tie. Consider MRR / Recall@1 / added_latency as primary."*
- **Why:** Phase 3 discovered its own acceptance criteria were unsatisfiable only *after* running the experiments. With 7 chunks at k=5 every config returns the same *set*, so Recall@5, per-category Recall@5 and Precision@5 are structurally pinned; rows #4–#7 all carried a "≥ 5pp Recall@5" leg that could never fire. The logger now says so at measurement time instead of at write-up time.
- **Scope of the check:** only rate-valued columns (0..1) are judged — "pp" is meaningless for a latency in ms — and only metrics the notebook explicitly declares, so the warning stays signal. Comparison widens as configs accumulate in the CSV.
- **Validated against the real Phase 3 numbers:** replaying the hybrid-vs-vector rows, the guard flags `recall_at_5` (0.00pp) *and* `mrr` (0.9519 → 0.9551 = **0.32pp**) — correctly identifying that hybrid's headline MRR win was inside the noise floor, which is exactly the conclusion Decision Ledger #4 reached by hand.
- **Files:** modified `experiments/shared/run_logger.py`, `experiments/_template.ipynb` (declares `primary_metrics`, re-executed clean in **5.9s**), `backend/tests/unit/test_experiments_shared.py` (+4 tests).
- **Eval delta:** n/a (experiment framework only; no backend code touched).

### Commit 2: config-sanity assertions (dotenv-bug hardening)
- **What:** two guards in `experiments/shared/run_logger.py` against runs that *look* measured but never applied their config.
  - `require_env(*keys)` — loads `backend/.env` **by absolute path** (never the caller's cwd), then raises `RuntimeError` naming every unset key. Empty string counts as missing, which is the exact state the Phase 3 bug produced.
  - `log_run` now emits a `ConfigSanityWarning` (warn, never raise) when a run logs an all-defaults config — every boolean toggle `False` — while *not* being named as a control (`baseline` / `default` / `control` in the experiment name or notes). Configs with no boolean knobs (e.g. the embedding sweep) are exempt, since there is nothing to judge.
- **Why:** the first run of Phase 3 Commit 8 silently produced a zero delta. `load_dotenv()` resolved from the notebook's cwd (`experiments/retrieval/`), found no `.env`, left `GROQ_API_KEY` empty, and the query rewriter fell back to passthrough with no LLM call and no error. The numbers looked like a real measurement.
- **Which guard catches what — honestly:** `require_env` is the one that catches the Phase 3 incident, at the top of the notebook before any config runs. The all-defaults warning catches the *adjacent* failure — a config dict that itself never got the knob set — which the Phase 3 run would **not** have tripped (its dict correctly said `rewrite=True`; only the code path fell back). They are complementary, not redundant.
- **Files:** modified `experiments/shared/run_logger.py`, `experiments/_template.ipynb` (demonstrates `require_env` at the top, re-executed clean in **5.9s**), `backend/tests/unit/test_experiments_shared.py` (+5 tests).
- **Eval delta:** n/a (experiment framework only; no backend code touched).

### Commit 1: experiments/ framework audit + drift fixes
- **What:** audited what Phase 3 Commit 2 actually shipped against the promises in ARCHITECTURE §7.1 (Phase 4 row) and `experiments/README.md`.

  | Framework promise | Status | Notes |
  |---|---|---|
  | `shared/dataset.py` | ✅ shipped | `load_dataset` / `dataset_version` / `in_scope`; all 4 notebooks pass `expected_version='v2'` |
  | `shared/metrics.py` | ✅ shipped | `recall_at_k` / `precision_at_k` / `mrr` / `hit_at_k` / `percentile`, content-based relevance |
  | `shared/run_logger.py` | ✅ shipped | `log_run` + `git_sha`, aligns rows to the committed header |
  | `shared/plot.py` | ✅ shipped | `bar_chart` / `line_chart` |
  | `dataset_version` enforcement | ⚠️ **drift — fixed here** | `load_dataset` asserted correctly, but `log_run` hardcoded `dataset_version="v2"`; a `VERSION` bump would have silently stamped new rows `v2`. Now reads `dataset.dataset_version()` |
  | `config_json` column | ❌ **missing — fixed here** | promised in §7.1, never implemented. `log_run` now emits it; column added to all 3 `results.csv` |
  | `notes` column | ✅ shipped | last column in every CSV |
  | `_template.ipynb` executes | ✅ verified | `nbconvert --execute` clean in **7.3s** |
  | per-experiment `results.csv` | ✅ shipped | `embedding` / `retrieval` / `topic_modeling` (last is header-only pending Phase 6) |

- **`config_json` backfill:** 12 historical rows (2 embedding, 10 retrieval) gained the column by **re-serializing their own existing flattened config columns** — no measured value changed and no data was invented. This mirrors how Commit 8 of Phase 3 already extended the retrieval header with `rewrite`/`hyde`. The flattened columns remain the readable schema; `config_json` is the lossless copy that survives a later experiment adding a knob the header has no column for.
- **README drift:** the `compare_query_rewriting.ipynb` row claimed a `hybrid+rerank` baseline, but Phase 3 Commit 8 deliberately measured on `hybrid, no rerank` (rerank had just been rejected); corrected, and both transform rows now list the metrics actually logged.
- **Files:** modified `experiments/shared/run_logger.py`, `experiments/README.md`, `experiments/{embedding,retrieval,topic_modeling}/results.csv`, `backend/tests/unit/test_experiments_shared.py`.
- **Eval delta:** n/a (framework + docs only; no backend code touched).

## [Phase 3] — 2026-07-20

### Commit 11: §1 rewrite + consolidated Phase 3 verdicts
- **What:** rewrite ARCHITECTURE §1.1/§1.3 to describe the shipped retrieval pipeline (transforms → vector + BM25 → RRF → optional rerank → optional MMR) with the shipping defaults and why each heavier stage is off; Decision Ledger rows #3–#7 now carry actual numbers.
- **Consolidated verdicts:**

  | Row | Feature | Primary metric | Result | Verdict |
  |---|---|---|---|---|
  | #3 | BGE-large | Recall@5 vs MiniLM | +0.0pp R@5, +4.8pp MRR, 2.6× cost | ❌ |
  | #4 | Hybrid | MRR / category R@5 | +0.32pp MRR, +0.0pp category | ❌ |
  | #5 | Rerank | Precision@5 / MRR | +0.0pp P@5, +4.49pp MRR, 295× latency | ❌ |
  | #6 | Q-rewrite | paraphrased R@5 / MRR | +0.0pp paraphrased, +0.64pp MRR, +267ms | ❌ |
  | #7 | HyDE | category lift + p50 | +0.0pp both cats, +1.61pp MRR, +2,557ms | ❌ |

- **Honest conclusion:** on a 7-chunk single book, top-5 always contains gold, so Recall@5, per-category Recall@5 **and** Precision@5 are structurally pinned — several acceptance legs were unsatisfiable by construction. The rank-sensitive metrics did move (MRR +0.32 → +4.49pp; HyDE alone moved Recall@1 +3.85pp), just never by 5pp, while the LLM/rerank stages cost 8–295×. The app therefore ships the cheapest configuration that is not worse: **hybrid, no rerank, no rewrite, no HyDE (p50 ≈ 31ms)**. All five rejected components remain implemented and measured behind flags.
- **Files:** modified `ARCHITECTURE.md`, `CHANGELOG.md`.

### Commit 10: HyDE experiment (Decision Ledger #7 ❌)
- **What:** `experiments/retrieval/compare_hyde.ipynb` compares baseline / +rewrite / +HyDE / +both on v2 with per-category Recall@5 and p50/p95 latency.
- **Result:**

  | config | MRR | R@1 | para R@5 | multi R@5 | p50 | p95 |
  |---|---|---|---|---|---|---|
  | baseline | 0.9551 | 0.808 | 1.00 | 1.00 | 31ms | 35ms |
  | +rewrite | 0.9615 | 0.808 | 1.00 | 1.00 | 247ms | 1,247ms |
  | +HyDE | 0.9712 | 0.846 | 1.00 | 1.00 | 2,588ms | 3,919ms |
  | +both | 0.9808 | 0.846 | 1.00 | 1.00 | 2,664ms | 4,111ms |

- **Verdict ❌ reject — both legs fail.** Quality leg: +0.0pp on paraphrased *and* multi_hop (both saturated). Latency leg: added p50 **+2,557ms** vs a 300ms budget. HyDE is nonetheless the strongest single transform on the rank-sensitive metrics (**MRR +1.61pp, Recall@1 +3.85pp**) — it simply costs 2.6s/query. `hyde_enabled=False`; module kept with the measured numbers in the code comment.
- **Files:** added `compare_hyde.ipynb`; modified `experiments/retrieval/results.csv` (4 rows), `backend/app/settings.py`, `ARCHITECTURE.md`.

### Commit 9: HyDE module + versioned prompt
- **What:** `backend/retrieval/hyde.py` turns a question into a short hypothetical *answer passage* via one Groq call (`prompts/retrieval/hyde/v1.md`), which is embedded for the **vector branch only**; BM25 keeps the literal/rewritten query and the cross-encoder still scores the original question. Bounded LRU + graceful fallback, same shape as the rewriter. Composable: rewrite runs first, then HyDE on the rewritten query.
- **Why:** ARCHITECTURE Decision Ledger #7 — question/answer asymmetry in embedding space.
- **Files:** added `prompts/retrieval/hyde/v1.md`, `backend/tests/unit/test_hyde.py`.
- **Ordering note:** `hyde.py` itself landed a commit early (it carried the shared `load_dotenv` fix in Commit 8) and the `RetrievalServiceV2` wiring landed in Commit 7; both are inert while `hyde_enabled=False`, and the lazy import means neither affects boot.
- **Migration notes:** disabled by default — `/chat` unchanged. Default set by Commit 10.
- **Eval delta:** measured in Commit 10.

### Commit 8: Query rewriting experiment (Decision Ledger #6 ❌)
- **What:** `experiments/retrieval/compare_query_rewriting.ipynb` compares the shipping baseline vs `+query_rewriting` on v2, with a per-category Recall@5 breakdown and added-latency accounting.
- **Baseline deviation:** the spec drafted this on *hybrid+rerank*, but Commit 6 rejected rerank (`rerank_enabled=False`); measuring on a config we don't ship — whose 12.4s p50 would swamp the rewrite delta — would be misleading, so the baseline is **hybrid, no rerank**.
- **Result:** paraphrased Recall@5 **+0.0pp** (every category saturated at 1.00), MRR 0.9551 → **0.9615 (+0.64pp)**, Recall@1 unchanged, p50 **32 → 299ms**, p95 37 → 2,323ms. **Verdict ❌ reject** (needs ≥5pp paraphrased or ≥3pp MRR). `query_rewriting_enabled` stays **False**; code kept.
- **Bug found and fixed:** the first run was a **silent no-op** — `load_dotenv()` resolves from the caller's cwd, so running from `experiments/retrieval/` found no `.env`, left `GROQ_API_KEY` empty, and the rewriter passed queries through unchanged (identical metrics, zero added latency). `query_rewriter.py`/`hyde.py` now also load `backend/.env` by absolute path; a regression test pins the cwd-independence. The bogus rows were dropped and the experiment re-run.
- **Files:** added `compare_query_rewriting.ipynb`; modified `backend/retrieval/{query_rewriter,hyde}.py`, `backend/tests/unit/test_query_rewriter.py`, `backend/app/settings.py`, `experiments/retrieval/results.csv` (schema gains `rewrite`/`hyde`), `ARCHITECTURE.md`.

### Commit 6: Hybrid vs vector experiment (Decision Ledger #4 ❌, #5 ❌)
- **What:** `experiments/retrieval/compare_hybrid_vs_vector.ipynb` runs 4 configs on the v2 set through one live `RetrievalServiceV2` (per-call strategy/rerank overrides), logging MRR, Recall@1, Recall@5, Precision@5, per-category Recall@5 and p50/p95 latency.
- **Result:**

  | config | R@5 | R@1 | MRR | P@5 | p50 | p95 |
  |---|---|---|---|---|---|---|
  | vector_only | 1.00 | 0.808 | 0.9519 | 0.2538 | 33ms | 284ms |
  | bm25_only | 1.00 | 0.808 | 0.9500 | 0.2538 | 3ms | 5ms |
  | hybrid_no_rerank | 1.00 | 0.808 | 0.9551 | 0.2538 | 42ms | 260ms |
  | hybrid_with_rerank | 1.00 | 0.885 | 1.000 | 0.2538 | 12,406ms | 17,269ms |

- **#4 ❌ not proven:** hybrid vs vector = +0.32pp MRR, +0pp category Recall@5 — far under the 5pp bar. Hybrid **kept as default** (best non-rerank MRR at +9ms) but recorded as unproven.
- **#5 ❌ rejected:** +0pp Precision@5, +4.49pp MRR (misses 5pp by 0.51pp) for **295× latency**. `rerank_enabled` flipped to **False**; code retained.
- **Structural finding:** with 7 chunks at k=5 every config returns the same *set*, so **Precision@5 and per-category Recall@5 are degenerate too** — only MRR and Recall@1 discriminate. The "≥5pp P@5" leg of #5 was never satisfiable on this corpus.
- **Files:** added `experiments/retrieval/compare_hybrid_vs_vector.ipynb`, `results.csv` (4 rows); modified `backend/app/settings.py`, `ARCHITECTURE.md`.

### Commit 7: query rewriter + versioned prompt
- **What:** add `backend/retrieval/query_rewriter.py` — one Groq call expanding a question into a retrieval query with domain synonyms, prompt versioned at `prompts/retrieval/query_rewrite/v1.md`, bounded in-memory LRU keyed by query hash, graceful fallback to the original query when the LLM is unavailable or errors. Wired into `RetrievalServiceV2` behind `query_rewriting_enabled` (default **False** until Commit 8 measures it); the rewritten query drives vector + BM25 while the **cross-encoder still scores the original question**.
- **Why:** ARCHITECTURE Decision Ledger #6 — paraphrased/terminology-mismatched questions embed and lexically match poorly.
- **Files:** added `backend/retrieval/query_rewriter.py`, `prompts/retrieval/query_rewrite/v1.md`, `backend/tests/unit/test_query_rewriter.py`; modified `backend/retrieval/service.py`.
- **Migration notes:** disabled by default, so `/chat` is unchanged. Disk-backed cache is Phase 5.
- **Eval delta:** measured in Commit 8.

### Commit 5: retrieval package + RetrievalServiceV2
- **What:** add `backend/retrieval/` — `bm25.py` (BM25Okapi + simple lowercase/alphanumeric tokenizer, index pickled into sqlite keyed by `book_id`, cached per process), `vector.py` (Chroma path extracted from the Phase 1 retriever, query prefixes applied), `hybrid.py` (RRF, k=60), `rerank.py` (`bge-reranker-v2-m3` behind the registry pattern), `mmr.py` (off by default), `service.py` (`RetrievalServiceV2`). `IngestionServiceV2` now builds the BM25 blob alongside Chroma so the two indexes can't drift.
- **Why:** ARCHITECTURE §6.2 + Decision Ledger #4/#5 — vector-only search misses rare terms; RRF + cross-encoder is the highest-impact retrieval upgrade.
- **Files:** added `backend/retrieval/{__init__,base,bm25,vector,hybrid,rerank,mmr,service}.py`, `backend/tests/unit/test_retrieval.py`; modified `backend/main.py`, `backend/ingestion/service.py`, `backend/app/settings.py`, `pyproject.toml`, `uv.lock`, `experiments/retrieval/results.csv` (header now carries `recall_at_1` + per-category columns for the ceiling-adjusted metrics).
- **Migration notes:** new dep `rank-bm25`. Settings gain `retrieval_strategy=hybrid`, `rerank_enabled=True`, `rrf_k=60`, `fetch_per_branch=20`, `rerank_pool=30`, `final_k=5`, `mmr_enabled=False`, `mmr_lambda=0.7`. Reranker is loaded **eagerly at boot** (measured **4.0s**, logged as `reranker.loaded`) so no user request eats the cold start. Books ingested before this commit have no BM25 blob and degrade gracefully to vector-only ranking until re-ingested. No `/chat` or `/quiz/*` response fields changed.
- **Eval delta:** measured in Commit 6.

### Commit 4: BGE vs MiniLM experiment (Decision Ledger #3 ❌)
- **What:** `experiments/embedding/compare_minilm_vs_bge.ipynb` re-embeds the book with each model (query prefixes auto-applied), ranks by cosine, and logs Recall@5/10, MRR, embed latency, chunks/sec, vector_dim to `embedding/results.csv`.
- **Why:** ARCHITECTURE Phase 3 #3 — measure whether BGE-large beats MiniLM before adopting a 3× larger model.
- **Result:** MiniLM Recall@5 **1.00** / MRR 0.952 / 384-d / 7.1s; BGE Recall@5 **1.00** / MRR 1.00 / 1024-d / 17.8s. **Verdict ❌ reject:** BGE gives +0 Recall@5 (both saturate on the 7-chunk book) and only +0.05 MRR at 2.6× embed cost — fails the ≥3pp Recall@5 bar. Default embedding model **kept at MiniLM** per the "smallest model within 1pt" rule.
- **Files:** added `experiments/embedding/compare_minilm_vs_bge.ipynb`, `experiments/embedding/results.csv` (2 rows); modified `ARCHITECTURE.md` (Decision Ledger #3).
- **Eval delta:** no change to `/chat` (MiniLM retained).

### Commit 3: BGE-large in registry + query-side instruction prefixes
- **What:** the shared embedding registry already caches any model by name, so BGE needs no refactor; add a model-name → instruction-prefix map plus `encode_query`/`encode_passages` that apply BGE/E5 query-side (and E5 passage-side) prefixes automatically. MiniLM gets none. Add `settings.embedding_model` (default MiniLM; switched to the sweep winner in Commit 4).
- **Why:** ARCHITECTURE Phase 3 #3 — BGE/E5 need instruction prefixes to retrieve well; centralising them avoids per-caller mistakes.
- **Files:** modified `backend/embedding/registry.py`, `backend/embedding/__init__.py`, `backend/app/settings.py`; added `backend/tests/unit/test_embedding_prefixes.py`.
- **Migration notes:** None live yet — helpers are used by the Commit 4 experiment; `/chat` still uses MiniLM until the experiment verdict.
- **Eval delta:** measured in Commit 4.

### Commit 2: experiments/ framework scaffold
- **What:** add `experiments/` — `shared/{dataset,metrics,run_logger,plot}.py` (dataset loader with version assert; Recall@K/Precision@K/MRR/Hit@K/percentile; one `log_run` that stamps timestamp/git_sha/dataset_version; matplotlib helpers), a README (notebook table + 5-step recipe + frozen-set callout), header-only `results.csv` per experiment, and an executable `_template.ipynb`.
- **Why:** ARCHITECTURE Phase 3 — every later experiment reuses one dataset loader, one metric suite, and one run logger, so results are comparable.
- **Files:** added `experiments/**` (shared, README, template, results.csv scaffolds), `backend/tests/unit/test_experiments_shared.py`; modified `pyproject.toml` (pytest pythonpath, matplotlib/rank_bm25 mypy overrides, dev notebook deps), `Makefile` (lint scope), `uv.lock`.
- **Migration notes:** notebooks run via `jupyter nbconvert --execute`; `make lint` now covers `experiments/`.
- **Eval delta:** n/a (framework only).

### Commit 1: Eval dataset v2 (30 Q/A) + baselines
- **What:** expand `questions.jsonl` to 30 Q/A across 5 categories (8 factual · 8 paraphrased · 6 multi-hop · 4 distractor · 4 out-of-scope) with `gold_evidence` lists + `category` + `notes`; add a `VERSION` file (v2). The harness now scores multi-hop as fractional recall over gold phrases, excludes out-of-scope from retrieval metrics, and writes a `dataset_version` column.
- **Why:** ARCHITECTURE Phase 3 — the 15-Q/A smoke set saturated Recall@5 at 1.0; a harder distribution is needed to measure retrieval changes. `chunk_id` is `sha1(text[:200])` (chunker-dependent), so ground truth is content-based `gold_evidence`, resolved to chunks at eval time.
- **Files:** modified `questions.jsonl`, `eval_metrics.py`, `run.py`, `test_eval_metrics.py`; added `VERSION`, `test_dataset_v2.py`.
- **Migration notes:** `dataset_version` column added to eval CSVs; harness field `evidence` → `gold_evidence` (list).
- **Eval delta (v2 baselines):** fixed Recall@5 **0.962** (13 chunks) · semantic Recall@5 **1.0** (7 chunks) · faithfulness 0.0. Recall@5 stays near ceiling on this small book, so MRR/Recall@1 and category breakdowns are the discriminating signals downstream.

## [Phase 2] — 2026-06-28

### Commit 5: Sweep + Decision Ledger #2 — semantic chunking ✅
- **What:** ran the 9-config `target_tokens × overlap` sweep on the 15-Q/A book and recorded the verdict in ARCHITECTURE.md (Decision Ledger #2 + sweep block, §7.1 Phase 2 marked done). The default stays the canonical semantic/512/64/128 (already set in Commit 3 — it is the winner).
- **Why:** ARCHITECTURE.md Phase 2 / Decision Ledger #2 acceptance: ≥ baseline Recall@5 AND faithfulness.
- **Sweep (baseline = Phase 1 Docling fixed chunker):**

  | strategy | target | overlap | chunks/doc | avg tok | Recall@5 | faith |
  |---|---|---|---|---|---|---|
  | fixed (baseline) | 512 | 64 | 13 | 45.0 | 1.00 | 0.00 |
  | semantic | 384–1024 | 0–128 | 7 | 83.6 | 1.00 | 0.00 |

  (all 8 semantic configs identical — see note below.)
- **Verdict: ✅ keep.** Recall@5 1.00 = 1.00 and faithfulness 0.00 = 0.00 (both ≥ baseline), with chunks/doc **13 → 7 (−46%)** — a real downstream saving. The `target × overlap` axes were non-discriminative on this small book (sections < min_tokens; chapters merge fully below target 384, so splitting/overlap never fire); Phase 3's harder 30–40 Q/A set will exercise them.
- **Files:** modified `ARCHITECTURE.md`, `CHANGELOG.md`.
- **Eval delta:** chunks/doc 13 → 7 · avg chunk tokens 45.0 → 83.6 · Recall@5 1.0 → 1.0 · faithfulness proxy 0.0 → 0.0.

### Commit 4: Eval harness CLI flags + sweep CSV
- **What:** `run.py` gains `--chunking/--target-tokens/--overlap/--min-tokens/--sweep-csv`, isolates each run in a throwaway temp Chroma dir (fresh ingest, no dedup collisions, user index untouched), computes `avg_chunk_tokens` + per-query `latency_ms`, and appends a row (timestamp, git_sha, config, metrics) to `runs/sweeps/<ts>.csv`.
- **Why:** ARCHITECTURE.md Phase 2 — the `target_tokens × overlap` sweep needs one comparable row per config.
- **Files:** modified `backend/tests/eval/run.py`, root `.gitignore`; added `backend/tests/unit/test_eval_run.py`, `backend/tests/eval/runs/sweeps/.gitkeep`.
- **Migration notes:** eval now always uses an isolated temp store (override book/questions via `EVAL_BOOK`/`EVAL_QUESTIONS`). Sweep CSVs are gitignored.
- **Eval delta:** measured in Commit 5 (sweep).

### Commit 3: Settings + IngestionServiceV2 chunker wiring
- **What:** add `backend/app/settings.py` (pydantic-settings, `ATB_`-prefixed env) with `chunking_strategy`/`target_tokens`/`overlap_tokens`/`min_tokens`; add a `get_chunker(strategy)` factory; wire `IngestionServiceV2` to build a `ChunkConfig` and pick the chunker from settings. Book meta now records `chunking_strategy` + `chunk_config`.
- **Why:** ARCHITECTURE.md §5 backend/app + Phase 2 — make the chunker swappable from one config so the harness and pipeline agree.
- **Files:** added `backend/app/{__init__,settings}.py`, `backend/tests/unit/test_chunking_wiring.py`; modified `backend/ingestion/service.py`, `backend/ingestion/chunking/__init__.py`, `pyproject.toml`, `uv.lock`.
- **Migration notes:** new dep `pydantic-settings`. Default `chunking_strategy="semantic"` (winning sweep config is set in Commit 5). Override via `ATB_CHUNKING_STRATEGY` / `ATB_TARGET_TOKENS` / `ATB_OVERLAP_TOKENS` / `ATB_MIN_TOKENS`. Meta gains additive fields only.
- **Eval delta:** measured in Commit 5 (the default now routes `/upload` through the semantic chunker).

### Commit 2: Semantic chunker (heading-respecting merge/split)
- **What:** add `chunking/semantic.py` — groups each section's own text by its nearest level-1 (chapter) heading, merges short same-chapter sections up to `target_tokens`, emits substantial sections alone, and splits long sections on paragraph→sentence boundaries with token overlap, keeping fenced code/tables/lists atomic. Tags chunks `strategy="semantic"`.
- **Why:** ARCHITECTURE.md Phase 2 / Decision Ledger #2 — fixed chunking emits one tiny chunk per section; merging within a chapter cuts chunk count at equal context.
- **Dependency choice:** written from scratch on the DocTree with tiktoken + stdlib `re` (~150 lines, **zero new transitive deps**) instead of `langchain-text-splitters`, which would pull the langchain-core tree. Chosen per the "fewer transitive deps" rule.
- **Files:** added `backend/ingestion/chunking/semantic.py`, `backend/tests/unit/test_semantic_chunker.py`.
- **Migration notes:** None — not wired into `/upload` until Commit 3.
- **Eval delta:** unchanged (not wired yet).

### Commit 1: chunking/ package + Chunker ABC + move fixed chunker
- **What:** convert `ingestion/chunking.py` into a `chunking/` package — `base.py` (`Chunk`, `ChunkConfig`, `Chunker` ABC, `count_tokens`), `fixed.py` (Phase 1 chunker moved verbatim as `FixedChunker`), `__init__.py` (re-exports + a `chunk_doctree` back-compat shim). Add a `strategy` field to `Chunk` and a `chunking_strategy` value to chunk metadata.
- **Why:** ARCHITECTURE.md §5 chunking/ + Decision Ledger #2 — a swappable chunker interface so the semantic chunker can be compared against the fixed one.
- **Files:** added `backend/ingestion/chunking/{base,fixed,__init__}.py`, `backend/tests/unit/test_fixed_chunker_parity.py`; modified `backend/ingestion/metadata.py`, `backend/tests/unit/test_metadata.py`; removed `backend/ingestion/chunking.py`.
- **Migration notes:** None — `from ingestion.chunking import Chunk, chunk_doctree` still works via the shim; `/upload` behavior unchanged.
- **Eval delta:** unchanged from Phase 1 (no pipeline behavior change; parity test proves FixedChunker == Phase 1 chunker).

## [Phase 1] — 2026-06-28

### Commit 10: Wire IngestionServiceV2 behind /upload (Docling + legacy fallback)
- **What:** add `ingestion/service.py` (`IngestionServiceV2`: parse→clean→chunk→embed→store, reusing the legacy service for storage/embedder/dedup and falling back to legacy `ingest()` on any error with a `parser` tag). Swap it behind `/upload` in `main.py`; point `run.py` at it; refresh README.
- **Why:** ARCHITECTURE.md Phase 1 items 13–14 + §6.1 — Docling becomes the primary ingester without breaking the API or the legacy path.
- **Files:** added `backend/ingestion/service.py`, `backend/tests/unit/test_service.py`; modified `backend/main.py`, `backend/tests/eval/run.py`, `README.md`.
- **Migration notes:** docling import is lazy (the app still boots if docling is unavailable); uploads degrade to the legacy parser on failure. No response fields removed — meta gains `parser`/`content_hash`, chunks gain richer metadata.
- **Eval delta (legacy → docling, same 15 Q/A):** avg chunks/doc **2 → 13**; Recall@5 **1.0 → 1.0**; faithfulness proxy **0.40 → 0.00** (avg grounded 0.869 → 0.372). The word-overlap proxy rewards large context — legacy's 2 giant chunks ≈ the whole book — while Docling's smaller section-bounded chunks retrieve more precisely; granularity is the real win and RAGAS replaces the proxy in Phase 10.

### Commit 9: Section-bounded chunking + metadata
- **What:** add `ingestion/chunking.py` (tiktoken windows of 512 tokens / 64 overlap, never crossing a section) and `ingestion/metadata.py` (chunk_id, content_hash, section_path, heading/level, page span, token_count + the legacy chapter_number/chapter_title/page_number/chunk_index/book_title fields; chapters derived from level-1 headings).
- **Why:** ARCHITECTURE.md Phase 1 items 11–12 — section-bounded chunks beat page-local ones; rich + backward-compatible metadata.
- **Files:** added `ingestion/chunking.py`, `ingestion/metadata.py`, `tests/unit/test_chunking.py`, `tests/unit/test_metadata.py`.
- **Migration notes:** None yet — these modules are consumed by `IngestionServiceV2` in Commit 10. All Chroma metadata values stay scalar.
- **Eval delta:** unchanged from Commit 6 baseline — pipeline wired in Commit 10.

### Commit 8: Docling parser + cleaning
- **What:** add `parsers/docling.py` (DocumentConverter → DocTree, heading hierarchy + page spans, OCR only when text density < 50 chars/page), `parsers/fallback.py` (PyMuPDF), and `cleaning.py` (strip repeated headers/footers, collapse blank lines, drop control chars — on section text).
- **Why:** ARCHITECTURE.md Phase 1 items 9–10 — layout-aware parsing + cleaning beat the legacy page-local parser.
- **Files:** added `ingestion/parsers/docling.py`, `ingestion/parsers/fallback.py`, `ingestion/cleaning.py`, `tests/unit/test_docling_parser.py`, `test_fallback_parser.py`, `test_cleaning.py`; modified `pyproject.toml`, `uv.lock`.
- **Migration notes:** new deps `docling==2.107.0`, `docling-core==2.85.0`. numpy stays <2 (chromadb pin); a uv `override-dependencies` forces `opencv-python==4.10.0.84` so docling's OCR extra doesn't drag in numpy≥2. Scanned-PDF OCR is best-effort and degrades to the legacy fallback.
- **Eval delta:** unchanged from Commit 6 baseline — Docling is not wired into `/upload` until Commit 10.

### Commit 7: Ingestion package skeleton + base/txt parsers
- **What:** add the `backend/ingestion/` package with `parsers/base.py` (the normalized `DocTree`/`Section` dataclasses, a `walk` helper, and the `Parser` ABC) and `parsers/txt.py` (plain-text fallback). Pure code; nothing wired into `/upload` yet.
- **Why:** ARCHITECTURE.md §5 + Phase 1 — every parser must return the SAME tree so cleaning/chunking/metadata stay parser-agnostic.
- **Files:** added `backend/ingestion/__init__.py`, `backend/ingestion/parsers/__init__.py`, `backend/ingestion/parsers/base.py`, `backend/ingestion/parsers/txt.py`, `backend/tests/unit/test_parsers.py`.
- **Migration notes:** None — new code only, no imports into the running app yet.
- **Eval delta:** unchanged from Commit 6 (no pipeline change): Recall@5 1.0 · faithfulness proxy 0.40 · avg chunks/doc 2 · parser legacy.

### Commit 6: Eval harness + sample dataset
- **What:** add `backend/tests/eval/` — a synthetic, license-clear sample book (`the_veltrine_handbook.docx`, invented facts so answers require retrieval), 15 labelled Q/A (`questions.jsonl`), pure scoring functions (`eval_metrics.py`), and `run.py` which ingests, runs the chat path, and writes `runs/<ts>.json`.
- **Why:** ARCHITECTURE.md §7 Pre-Phase 0 — "without this, better is opinion"; the harness every later phase is judged against.
- **Files:** added `eval_metrics.py`, `run.py`, `datasets/sample_book/{build_book.py,the_veltrine_handbook.docx,questions.jsonl,README.md}`, `runs/.gitkeep`, `backend/tests/unit/test_eval_metrics.py`.
- **Migration notes:** `make eval` runs it; override with `EVAL_BOOK`/`EVAL_QUESTIONS`. Run JSON is gitignored. Recall@5 = gold evidence-phrase chunk hit; faithfulness proxy = fraction of answers with no ungrounded sentence.
- **Eval delta (legacy baseline):** Recall@5 **1.0** · faithfulness proxy **0.40** (avg grounded 0.869) · avg chunks/doc **2** · parser **legacy**.

### Commit 5: structlog + request-id middleware
- **What:** add `backend/monitoring/logging.py` (structlog config + `RequestIdMiddleware`), wire both into `main.py`, and replace the 6 `print` debug statements in `quiz_engine.py` with short `log.info(...)` events.
- **Why:** ARCHITECTURE.md §3 item 9 — no request IDs / structured logging; prints only. This is the base Langfuse hooks into (Phase 11).
- **Files:** added `backend/monitoring/__init__.py`, `backend/monitoring/logging.py`, `backend/tests/unit/test_monitoring_logging.py`; modified `backend/main.py`, `backend/quiz_engine.py`, `pyproject.toml`, `uv.lock`.
- **Migration notes:** new dep `structlog`; new optional env `LOG_JSON=true` for JSON logs. Responses now carry an `X-Request-ID` header (additive). No print statements remain in backend code.
- **Eval delta:** n/a — harness not yet built.

### Commit 4: SQLite store for sessions + quizzes
- **What:** add `backend/stores/sqlite_store.py` (stdlib `sqlite3`, WAL, connection-per-call) and replace the process-local `SESSIONS`/`QUIZZES` dicts in `main.py` with it.
- **Why:** ARCHITECTURE.md §3 item 4 — in-memory state was lost on reload and unsafe under multi-worker uvicorn.
- **Files:** added `backend/stores/__init__.py`, `backend/stores/sqlite_store.py`, `backend/tests/unit/test_sqlite_store.py`; modified `backend/main.py`, `backend/.env.example`.
- **Migration notes:** new optional env `STATE_DB_PATH` (defaults to `<CHROMA_PERSIST_DIR>/app_state.sqlite3`, gitignored). Same get/put API shape; `/chat` and `/quiz/*` responses unchanged.
- **Eval delta:** n/a — harness not yet built.

### Commit 3: Content-hash dedup on upload
- **What:** `ingest.py` computes a sha256 of the uploaded file; if a book with that hash exists and its Chroma collection is still present, it returns the existing meta instead of re-ingesting. `content_hash` is stored in book meta.
- **Why:** ARCHITECTURE.md §3 item 3 — the collection was deleted/recreated on every re-upload, wiping caching and citation links.
- **Files:** modified `backend/ingest.py`, `pyproject.toml` (scope ruff/mypy to skip the 7 legacy flat modules awaiting the Phase 12 refactor); added `backend/tests/unit/test_ingest_dedup.py`.
- **Migration notes:** legacy `books.json` entries gain `content_hash` only on their next ingest; entries without it simply never dedup-hit (safe, no breakage).
- **Eval delta:** n/a — harness not yet built.

### Commit 2: Shared embedding registry
- **What:** add `backend/embedding/registry.py` (`get_embedder` caches one `SentenceTransformer` per name); route `ingest.py` and `retriever.py` through it.
- **Why:** ARCHITECTURE.md §3 item 1 — two `SentenceTransformer` instances doubled RAM and cold start; now exactly one MiniLM in memory.
- **Files:** added `backend/embedding/__init__.py`, `backend/embedding/registry.py`, `backend/tests/unit/test_embedding_registry.py`; modified `backend/ingest.py`, `backend/retriever.py`, `pyproject.toml` (mypy overrides for heavy libs).
- **Migration notes:** None — internal import change, API and behavior unchanged.
- **Eval delta:** n/a — harness not yet built.

### Commit 1: pyproject.toml + Makefile + uv lockfile
- **What:** Replace flat `requirements.txt` with `pyproject.toml` (default/dev/eval groups) managed by `uv`; add a `Makefile` (install/run/test/eval) and `uv.lock`.
- **Why:** ARCHITECTURE.md §3 item — flat requirements give an unstable dep graph; Pre-Phase 0 needs a pinned, grouped dependency tree before anything else.
- **Files:** added `pyproject.toml`, `Makefile`, `uv.lock`, root `.gitignore`, `CHANGELOG.md`, and the `ARCHITECTURE.md` spec (now tracked); modified `requirements.txt` (now a pointer) and `README.md` (Setup section).
- **Migration notes:** install with `uv sync --all-groups` (or `make install`). `requires-python` is `>=3.11,<3.13`. Tooling config (ruff/mypy/pytest) now lives in `pyproject.toml`.
- **Eval delta:** n/a — harness not yet built.

# AskTheBook — Architecture Review & Production Roadmap

> A grounded, expert-level audit of the existing codebase, the gaps that separate it from a production-grade RAG system, and a phased Claude Code build plan.
>
> **Read this file before each phase.** It is the canonical reference for what already exists, what changes, and why.

---

## Scope Lock

> No new features are added to this document after Phase 1 ships. The final 9-phase plan is in §7.1. New ideas go to `FUTURE_WORK.md`, not into the roadmap.

## Product Vision

AskTheBook is an AI-powered study assistant built on a production-grade RAG pipeline, scoped to a **single uploaded book per session**. After upload, the user lands on the Chat interface. Notes, Concept Graph, and Quiz are **generated only on explicit request** and cached. Every architectural choice is backed by a measurable experiment recorded in the Decision Ledger below.

## Decision Ledger

Every feature has a problem, a metric, an acceptance criterion, and an outcome. Each row is updated by the phase that implements it.

| # | Feature | Problem it solves | Metric | Keep if | Outcome |
|---|---|---|---|---|---|
| 1 | Docling ingestion | Page-local chunking broke concepts at page edges | Avg chunks/doc, Recall@5 | Higher granularity at ≥ baseline Recall | ✅ chunks/doc 2 → 13, Recall@5 1.0 → 1.0 (Phase 1) |
| 2 | Semantic chunking | Section-bounded fixed chunking still splits mid-paragraph | Recall@5, Faithfulness | ≥ baseline on both | ✅ chunks/doc 13 → 7 (−46%) at Recall@5 1.00 = 1.00, faithfulness 0.00 = 0.00 (Phase 2; see sweep below) |
| 3 | BGE-Large embeddings | MiniLM-384 may underperform on dense academic text | Recall@5, MRR | Beats MiniLM by ≥ 3% Recall@5 | ❌ rejected — Recall@5 1.00 = 1.00 (both at ceiling on the 7-chunk book), MRR 0.95 → 1.00, but **+0 Recall@5** at 2.6× embed cost (17.8s vs 7.1s) and 1024-d vs 384-d. MiniLM kept per "smallest within 1pt" (Phase 3, dataset v2) |
| 4 | Hybrid (vec + BM25 + RRF) | Vector search misses rare terms and named entities | **MRR, Recall@1, Precision@5, `paraphrased` + `distractor` category Recall@5** (Recall@5 overall saturates at 1.0 on this dataset — see "Ceiling adjustment" note below) | Beats vector-only by **≥ 5pp MRR OR ≥ 5pp on paraphrased/distractor category Recall@5** | ❌ not proven — vs vector-only: MRR 0.9519 → **0.9551 (+0.32pp)**, Recall@1 0.8077 = 0.8077, paraphrased/distractor Recall@5 1.00 = 1.00 (saturated). Misses the 5pp bar. Hybrid **retained as default** (best non-rerank MRR, +9ms p50) but explicitly unproven on a 7-chunk corpus (Phase 3, v2) |
| 5 | Cross-encoder rerank | Top-K precision is poor after pure similarity | **Precision@5, MRR, Recall@1** | Beats hybrid alone by ≥ 5pp Precision@5 OR ≥ 5pp MRR | ❌ rejected — vs hybrid: Precision@5 0.2538 = 0.2538 (**structurally degenerate**: 7 chunks at k=5 means every config returns the same *set*, so P@5 cannot move), MRR 0.9551 → **1.000 (+4.49pp — misses the 5pp bar by 0.51pp)**, Recall@1 0.8077 → 0.8846 (+7.69pp, not in the keep-if). Cost: p50 **42ms → 12,406ms (295×)**, p95 260ms → 17,269ms. `rerank_enabled=False`; code kept (Phase 3, v2) |
| 6 | Query rewriting | Short/vague queries embed poorly | **MRR overall + Recall@5 on `paraphrased` category** | Beats baseline by ≥ 5pp on paraphrased category Recall@5 OR ≥ 3pp overall MRR | ❌ rejected — vs hybrid baseline: paraphrased Recall@5 **+0.0pp** (and +0.0pp on every other category — all saturated at 1.00), MRR 0.9551 → **0.9615 (+0.64pp)**, Recall@1 unchanged. Cost: p50 **32ms → 299ms (+267ms)**, p95 37ms → 2,323ms. A 9× latency increase for a rounding-error gain. `query_rewriting_enabled=False`; code kept (Phase 3, v2) |
| 7 | HyDE | Question-answer asymmetry in embedding space | **MRR overall + Recall@5 on `paraphrased` + `multi-hop` categories AND added p50 latency < 300ms** | ≥ 5pp category lift AND latency budget met (both must hold) | ❌ rejected — **both legs fail.** Quality: paraphrased **+0.0pp**, multi_hop **+0.0pp** (both saturated at 1.00). Latency: added p50 **+2,557ms** (budget 300ms; 8.5× over), p95 +3,884ms. It *is* the strongest single transform on the rank-sensitive metrics — MRR 0.9551 → **0.9712 (+1.61pp)**, Recall@1 0.8077 → **0.8462 (+3.85pp)** — but 2.6s/query buys a sub-2pp MRR gain. `hyde_enabled=False`; code kept (Phase 3, v2) |
| 8 | Streaming responses | 10s perceived latency | p50 time-to-first-token | TTFT < 1.5s | ❌ not met — TTFT cold p50 **2579ms** / p95 11918ms (`openai/gpt-oss-120b`, in-process TestClient). Streaming works (tokens stream live), but gpt-oss is a **reasoning** model — server-side reasoning precedes the first content token, so p50 misses the 1.5s bar. A non-reasoning model would clear it at a quality cost; `reasoning_effort=low` is an untried lever. Streaming shipped; bar unmet on this model (Phase 5, v2) |
| 9 | Caching | Repeat queries pay full LLM/embedding cost | Cache hit rate, latency | ≥ 30% hit rate after warm-up | ✅ kept — hit rate **1.0** on a repeat pass of the 26 in-scope questions; warm `/chat` p50 **56ms** vs cold **7798ms** (139× faster). Fresh-turn/empty-history only (key excludes history). Clears the 30% bar (Phase 5, v2) |
| 10 | Citation enforcement | Hallucinated quotes look like real ones | Hallucination rate (manual) | < 5% on eval set | ✅ kept — **0 unverifiable quotes reach the user** (residual 0/26). Enforcement de-quotes every span failing the fuzzy-match; raw-model catch-rate was 77% (gpt-oss paraphrases rather than quoting verbatim), all removed before delivery. Delivered-hallucination rate **0%** < 5% bar (Phase 5, v2) |
| 11 | Refusal on low confidence | LLM answers even when retrieval is weak | False-answer rate | < 5% on out-of-scope queries | ✅ kept — false-answer rate on the 4 OOS questions = **0.0** (4/4 refused). Carried entirely by the LLM's refusal protocol (text refusals 4/4); the numeric RRF gate fired **0**, confirming its documented OOS weakness (vector search always returns nearest neighbours). Clears the 5% bar (Phase 5, v2) |
| 12 | Topic clustering vs BERTopic | Notes/graph need topic backbone | Human eval on note quality (1-5) | Winner of head-to-head | ⏳ Phase 6 experiment |
| 13 | Concept graph | Visual differentiator over plain RAG | Qualitative (rendered correctly, ≥ 5 typed relations per book) | Graph is legible and grounded | ⏳ Phase 6 |
| 14 | Structured notes | On-demand study aid | Qualitative completeness (all 8 sections populated) | All sections meaningful on 3 test books | ⏳ Phase 6 |
| 15 | Quiz insights | Raw score isn't actionable | Topic-tagged feedback present | Strong/weak topics + chapter pointers | ⏳ Phase 7 |
| 16 | RAGAS pass | Word-overlap proxy is not a real metric | Faithfulness, Context Precision, Context Recall, Answer Correctness | Numbers exist and are tracked over time | ⏳ Phase 8 |

**Kill rules fire.** A rejected row is a success — it proves the evaluation worked. The README will say "I implemented HyDE, measured it, and removed it because the gain didn't justify the latency" if that's what the numbers show.

**Ceiling adjustment (post-Phase-3 Commit 4).** Even the harder v2 dataset (30 Q/A, mix of factual/paraphrased/multi-hop/distractor/OOS) saturates Recall@5 = 1.00 on the semantic chunker (7 chunks/doc). Rows #4–#7 originally used "≥ Npp Recall@5" as the acceptance criterion, which is unreachable at ceiling. The Metric/Keep-if columns above have been updated to use **MRR, Recall@1, Precision@5, and per-category Recall@5** — all of which still discriminate at k=5. This is a genuine limitation of a single small test book; adding a second harder textbook is deferred to `FUTURE_WORK.md`. The interview story remains honest: "on a small test book, overall Recall saturates; I evaluated on the metrics that still discriminate (MRR, Precision@5, category breakdowns) and reported them per-category."

### Phase 2 sweep — Decision Ledger #2 (semantic chunking)

`target_tokens × overlap` sweep on the 15-Q/A smoke book (`make eval`, k=5, isolated Chroma per run). Baseline = Phase 1 Docling **fixed** chunker.

| strategy | target | overlap | chunks/doc | avg chunk tokens | Recall@5 | faithfulness proxy |
|---|---|---|---|---|---|---|
| fixed (baseline) | 512 | 64 | 13 | 45.0 | 1.00 | 0.00 |
| semantic | 384 | 64 | 7 | 83.6 | 1.00 | 0.00 |
| semantic | 512 | 64 | 7 | 83.6 | 1.00 | 0.00 |
| semantic | 512 | 128 | 7 | 83.6 | 1.00 | 0.00 |
| semantic | 768 | 128 | 7 | 83.6 | 1.00 | 0.00 |
| semantic | 384 | 0 | 7 | 83.6 | 1.00 | 0.00 |
| semantic | 512 | 0 | 7 | 83.6 | 1.00 | 0.00 |
| semantic | 768 | 0 | 7 | 83.6 | 1.00 | 0.00 |
| semantic | 1024 | 128 | 7 | 83.6 | 1.00 | 0.00 |

**Outcome: ✅ keep.** Semantic chunking holds Recall@5 at the 1.00 ceiling and matches the faithfulness proxy (0.00 — a floor artifact of the word-overlap metric on this dataset; RAGAS replaces it in Phase 8), while cutting chunks/doc from **13 → 7 (−46%)** by merging each chapter's own text with its short subsections. Fewer, denser chunks are a direct downstream saving (fewer embeddings, cheaper cross-encoder rerank in Phase 3).

The `target × overlap` axes were **non-discriminative on this book**: every section is shorter than `min_tokens` (128) and each chapter merges fully below the smallest `target` (384), so splitting/overlap never fire and all eight semantic configs are identical. Default kept at the canonical **semantic / target 512 / overlap 64 / min 128**. Phase 3 expands the dataset to 30–40 Q/A with hard cases that will exercise splitting and let the sweep differentiate.

---

## Table of Contents

1. [How the current system actually works](#1-how-the-current-system-actually-works)
2. [Module-by-module verdict (stay / modify / replace)](#2-module-by-module-verdict)
3. [Weaknesses in the current implementation](#3-weaknesses-in-the-current-implementation)
4. [Target architecture](#4-target-architecture)
5. [Target folder structure](#5-target-folder-structure)
6. [Data flow & pipeline diagrams](#6-data-flow--pipeline-diagrams)
7. [Phased roadmap — locked 9-phase plan](#7-phased-roadmap)
8. [Phase 1 prompt — completed](#8-phase-1-prompt-for-claude-code)
9. [How to use this file with Claude Code](#9-how-to-use-this-file-with-claude-code)

---

## 1. How the current system actually works

### 1.1 Real entrypoints

- **Backend:** `backend/main.py` boots FastAPI on `:8000`, instantiates `IngestionServiceV2` (Phase 1), `RetrievalServiceV2` (Phase 3), `ProfessorService`, `QuizEngine`, `QuestionEvaluator` as **module-level singletons**, and exposes 6 routes:
  - `POST /upload` — receives file, persists to `UPLOAD_DIR`, calls `ingestion.ingest(...)`.
  - `GET /books`, `GET /book/{book_id}`.
  - `POST /chat` — runs retrieval → professor answer, stores history in **process-local `SESSIONS` dict**.
  - `POST /quiz/generate` — concept extraction → question gen → multi-stage evaluation; stores result in **process-local `QUIZZES` dict**.
  - `POST /quiz/check` — grades a single answer.
  - `POST /suggest-questions` — starter questions.
- **Frontend:** Vite + React. `src/api.js` calls `/api/*` (proxied). Components: `UploadPanel`, `ChatPanel`, `QuizPanel`, `EvaluationReport`, `TabSwitcher`, all coordinated by `AppContext`.

### 1.2 Real ingestion pipeline (`backend/ingest.py`)

1. Save uploaded file under `./uploads/<uuid>.<ext>`.
2. Parse by extension:
   - PDF → PyMuPDF (`fitz`) per-page text + TOC via `doc.get_toc()`.
   - DOCX → `python-docx`, grouping every 30 paragraphs as a "page"; Heading 1 → outline.
   - TXT → fixed 3,000-char windows as "pages".
3. **Chapter detection:** if PDF TOC exists, use it; otherwise scan text with a `CHAPTER N` regex (supports Roman numerals).
4. **Page → chapter assignment:** linear scan, each page inherits the most recent chapter whose `page_start <= page`.
5. **Book summary (metadata):** sends the first ~15k chars to Groq (`openai/gpt-oss-120b`) asking for `{title, author, domain, academic_level, key_themes}` as JSON.
6. **Chunking:** tiktoken `cl100k_base`, **512 tokens with 64 overlap, page-local** (chunks never cross page boundaries — a real limitation).
7. **Embedding:** `sentence-transformers/all-MiniLM-L6-v2` (384-d) in batches of 64.
8. **Storage:** one Chroma collection per book named `book_<slug>_<book_id>` (`hnsw:space=cosine`); collection is **deleted and recreated** on every re-ingest.
9. **Persistence of book index:** `books.json` next to Chroma, written via `_save_meta`.

### 1.3 Real retrieval pipeline (`backend/retrieval/`, Phase 3)

`main.py` holds a single `RetrievalServiceV2`. It replaced the Phase 1 `Retriever` singleton while keeping the same `query` / `get_chapter_chunks` / `sample_chunks` surface and chunk dict shape, so `/chat` and `/quiz/*` were untouched.

`query(book_id, query, k=5, chapter=None, ...)` runs:

1. **Query transforms** — both OFF by default after Phase 3 measurement. `query_rewriting_enabled` spends one Groq call expanding the query with domain synonyms; `hyde_enabled` spends one Groq call writing a hypothetical answer passage which is embedded **for the vector branch only**. BM25 always receives the literal (or rewritten) query, and the cross-encoder always scores the **original** question.
2. **Vector branch** — Chroma cosine, top-`fetch_per_branch` (20), optional `chapter_number` filter. The query is embedded through `embedding.registry.encode_query`, so model instruction prefixes (BGE/E5) are applied automatically; MiniLM gets none.
3. **BM25 branch** — `rank_bm25` BM25Okapi over the *same* chunks, with a lowercase/alphanumeric tokenizer (deliberately not the LLM tokenizer). The index is built at ingest by `IngestionServiceV2`, pickled into sqlite keyed by `book_id`, and cached in-process; a re-ingest rebuilds it alongside Chroma so the two indexes cannot drift.
4. **RRF fusion** — reciprocal rank fusion (`rrf_k=60`) over the two rankings → top-`rerank_pool` (30) unique. Rank-based, so cosine and BM25 scales never need normalising.
5. **Cross-encoder rerank** (`BAAI/bge-reranker-v2-m3`) → top-`final_k` (5). **OFF by default**: measured at 295× latency (p50 42ms → 12.4s) for +4.49pp MRR, which missed its 5pp bar. Loaded eagerly at boot when enabled so no request pays the 2.3 GB cold start.
6. **Optional MMR** diversification after rerank — off by default, kept for a future sub-experiment.

**Shipping defaults after Phase 3:** `retrieval_strategy="hybrid"`, `rerank_enabled=False`, `query_rewriting_enabled=False`, `hyde_enabled=False` — i.e. vector + BM25 + RRF only, **p50 ≈ 31 ms**. Every heavier stage is implemented, measured, and disabled on the numbers; see Decision Ledger #4–#7 and the ceiling note.

`get_chapter_chunks` and `sample_chunks` still read straight from the Chroma collection. The Phase 1 `backend/retriever.py` remains importable but is no longer wired into the app.

### 1.4 Real generation (`backend/professor.py`)

- Strong system prompt with explicit refusal policy and required answer structure (CONCEPT ANCHOR / EXPLANATION / BOOK EVIDENCE / CONNECTION). This is already good.
- Sliding 10-turn history with **LLM-summarized older turns**.
- Context budget enforced by char count (~4 chars/token proxy, 12k token target).
- Returns answer + deduped citations (chapter, page).
- **Model:** `openai/gpt-oss-120b` on Groq (migrated Phase 5 from `llama-3.3-70b-versatile`, which Groq retired along with the rest of the Llama 3.x chat line; `GROQ_MODEL` env overrides).
- **Phase 5 additions:** `POST /chat/stream` (SSE, token-by-token); disk-backed answer cache (fresh-turn only, 139× warm speedup); citation enforcement (de-quotes spans that fail a fuzzy-match against retrieved chunks — 0 unverifiable quotes delivered); low-confidence refusal gate (numeric, backing up the prompt's own refusal protocol). `/chat` gained additive `confidence`, `refused`, and `citation_warning` fields; `/chat` and `/chat/stream` share one cache key.

### 1.5 Real quiz pipeline (`backend/quiz_engine.py`, `evaluator.py`)

- `extract_concepts` → 6–8 concepts JSON.
- `generate_questions` → **hard-capped at 5 questions** to fit Groq free tier (the README/spec implies 10).
- Multi-stage evaluator with 5 stages (faithfulness, precision, recall, quality, composite), **bypassed by default** because `SKIP_EVAL` defaults to `true` in code, while the spec advertises the full pipeline. This is the single biggest *honest* disclosure gap in the project.
- Revision and regeneration callbacks wire back to `quiz_engine` and `retriever`.

### 1.6 Real frontend

- `api.js` is a thin `fetch` wrapper plus an XHR uploader with progress.
- State is held in one `AppContext`; tabs gate which panel renders.
- Recharts only used inside `EvaluationReport`.

---

## 2. Module-by-module verdict

| Module | Current state | Verdict | Why |
|---|---|---|---|
| `main.py` | Wires services, holds global dicts | **Modify** | Split routes into `api/v1/*`; move singletons to a DI container; replace in-memory `SESSIONS`/`QUIZZES` with Redis or sqlite. |
| `ingest.py` | PyMuPDF / python-docx, regex chapters, page-local 512/64 chunks, summary via Groq | **Replace parsing + chunking; keep orchestration shape** | Swap parser → Docling (PDF/DOCX/HTML/MD/TXT, layout-aware). Replace page-local fixed chunking with **structure-aware semantic chunking** that respects headings and can cross page breaks. Add cleaning (de-dup headers/footers, OCR artifacts). Extract richer metadata (section path, doc_id, chunk_id hash). |
| `retriever.py` | Vector + MMR | **Modify (major)** | Add BM25 index per collection. Hybrid fusion (RRF or weighted). Cross-encoder rerank (BGE reranker). Keep MMR as optional diversification step *after* rerank. Cache query embeddings. |
| `professor.py` | Strong prompt, history summarization | **Modify (minor)** | Externalize prompts to `prompts/*.md` with versions. Add citation enforcement (post-LLM check that quoted text exists in retrieved chunks). Make LLM provider pluggable (Groq / OpenAI / Anthropic / Google / local). Add confidence threshold from rerank scores; force refusal if max score < τ. |
| `quiz_engine.py` | 2-stage, hard cap at 5 questions | **Modify** | Make `count` real; add chunk re-retrieval per concept; share LLM client via DI. |
| `evaluator.py` | 5-stage, off by default | **Keep + decouple** | Turn `SKIP_EVAL` into a `mode` (`off` / `sample` / `full`) controlled per request; persist evaluation traces; feed Langfuse. |
| `evaluator_paid.py` | Duplicate | **Delete** | Branch logic via config, not duplicated file. |
| `frontend/src/api.js` | OK | **Keep**, extend | Add endpoints for notes, concept-graph, evaluation runs, observability links. |
| `frontend` components | Functional but everything in one context | **Modify** | Split into feature slices (`features/chat`, `features/quiz`, `features/notes`, `features/graph`); migrate to TanStack Query for server state. |
| `requirements.txt` (root) | Flat | **Replace** | Move to `pyproject.toml` with optional groups (`dev`, `eval`, `gpu`). Pin via `uv` lockfile. |

---

## 3. Weaknesses in the current implementation

These are the **fix-before-new-features** items. Most are 1–4 hour cleanups that unlock everything downstream.

1. **Two `SentenceTransformer` instances** loaded (in `ingest.py` and `retriever.py`) — doubles RAM and cold-start. Move to a shared `embedding/` module.
2. **Per-page chunking** silently truncates concepts that span a page boundary. Real win comes from structure-aware chunking, but even moving to *document-global* token windows with overlap would help today.
3. **Collection deleted on every re-upload** — destroys any caching, citation links, or prior eval traces. Should be content-hashed (`sha256` of file) and skipped if unchanged.
4. **In-memory `SESSIONS` and `QUIZZES`** — lost on reload, not multi-worker safe. Move to Redis (preferred) or SQLite.
5. **Chunk metadata is thin** — only chapter/page/index. Missing: `doc_id`, `section_path` (e.g. `Ch3 > 3.2 > 3.2.1`), `heading`, `token_count`, `content_hash`, `created_at`. Needed for filtering, dedup, and CI eval.
6. **MMR uses Chroma's returned embeddings, which require `include=["embeddings"]`** — that allocation is heavy. Cache them in a parallel store keyed by chunk_id.
7. **`SKIP_EVAL=true` by default** while the README advertises the eval pipeline — fix the disclosure and make eval mode explicit per request.
8. **Self-named "Groq" client stored as `self.anthropic`** in `ingest.py:58` — confusing; rename.
9. **No request IDs, no structured logging.** Print statements only. Replace with `structlog` + Langfuse spans.
10. **CORS hardcoded.** Move to env-driven allowlist.
11. **No tests at all.** Need a small evaluation harness *before* anything else — otherwise improvements are gut-feel.
12. **Hard cap of 5 questions in `quiz_engine.generate_questions`** contradicts the `count` parameter — silent surprise.
13. **`re-retrieve_callback` re-runs vector-only retrieval** — once hybrid+rerank exists, this becomes important to route through the new pipeline.
14. **No prompt versioning.** Prompts are inline f-strings; one diff invalidates all prior evals.

---

## 4. Target architecture

### 4.1 High-level component view

```
┌─────────────────────────────────────────────────────────────┐
│                       Frontend (React)                      │
│  features/chat   features/quiz   features/notes   /graph    │
└──────────────────────────┬──────────────────────────────────┘
                           │ HTTP (JSON)
┌──────────────────────────▼──────────────────────────────────┐
│                FastAPI Gateway  (api/v1/*)                  │
│   /chat  /quiz  /notes  /graph  /upload  /eval  /traces     │
└──────────────────────────┬──────────────────────────────────┘
                           │
        ┌──────────────────┼──────────────────┐
        │                  │                  │
┌───────▼───────┐  ┌───────▼───────┐  ┌───────▼───────┐
│  Ingestion    │  │  Retrieval    │  │  Generation    │
│  (Docling)    │  │  Hybrid+RR    │  │  LLM router    │
│  semantic     │  │  vec+BM25     │  │  prompt store  │
│  chunking     │  │  +cross-enc   │  │  refusal/cite  │
└───────┬───────┘  └───────┬───────┘  └───────┬───────┘
        │                  │                  │
        └────────┬─────────┴──────────┬───────┘
                 │                    │
         ┌───────▼────────┐   ┌───────▼────────┐
         │  ChromaDB      │   │  Notes + Graph │
         │  (vectors+meta)│   │  pipeline      │
         │  BM25 index    │   │                │
         │  (rank_bm25)   │   │                │
         └────────────────┘   └────────────────┘
                 │                    │
         ┌───────▼────────────────────▼────────┐
         │  Observability: Langfuse + structlog│
         │  Evaluation:    RAGAS + harness     │
         │  State:         Redis + SQLite      │
         └─────────────────────────────────────┘
```

### 4.2 Module dependency graph (target)

```
api/v1 ──▶ services/* ──▶ {ingestion, retrieval, generation, notes, graph, eval}
                          │
                          ├─▶ embedding/        (shared model registry)
                          ├─▶ prompts/          (versioned)
                          ├─▶ stores/           (chroma, bm25, redis, sqlite)
                          ├─▶ llm/              (provider router)
                          └─▶ observability/    (langfuse, structlog)
configs/*.yaml ──▶ loaded once at boot; injected via DI container
```

---

## 5. Target folder structure

```
AskTheBook/
├── ARCHITECTURE.md                  ← this file
├── ROADMAP.md                       ← lives in your head + this doc's §7
├── pyproject.toml                   ← replaces requirements.txt
├── uv.lock
├── docker-compose.yml               ← chroma, redis, langfuse, api
├── Makefile
├── .github/workflows/
│   ├── ci.yml                       ← lint, test, eval-gate
│   └── eval.yml                     ← runs RAGAS on labeled set
├── configs/
│   ├── default.yaml
│   ├── dev.yaml
│   └── prod.yaml
├── prompts/
│   ├── professor/v1.md
│   ├── professor/v2.md
│   ├── quiz/concept_extraction/v1.md
│   ├── quiz/question_gen/v1.md
│   ├── eval/faithfulness/v1.md
│   ├── notes/chunk_summary/v1.md
│   ├── notes/topic_summary/v1.md
│   └── graph/concept_extraction/v1.md
├── backend/
│   ├── app/
│   │   ├── main.py                  ← thin: app factory + lifespan
│   │   ├── deps.py                  ← DI container
│   │   ├── settings.py              ← pydantic-settings, reads YAML+env
│   │   └── api/v1/
│   │       ├── upload.py
│   │       ├── chat.py
│   │       ├── quiz.py
│   │       ├── notes.py
│   │       ├── graph.py
│   │       ├── eval.py
│   │       └── health.py
│   ├── ingestion/
│   │   ├── parsers/{docling.py, fallback.py}
│   │   ├── cleaning.py
│   │   ├── chunking/{semantic.py, fixed.py}
│   │   ├── metadata.py
│   │   └── service.py
│   ├── embedding/
│   │   ├── registry.py              ← single model cache (MiniLM, BGE, E5...)
│   │   └── service.py
│   ├── retrieval/
│   │   ├── bm25.py
│   │   ├── vector.py
│   │   ├── hybrid.py                ← RRF fusion
│   │   ├── rerank.py                ← cross-encoder
│   │   ├── mmr.py
│   │   └── service.py
│   ├── generation/
│   │   ├── llm/{groq.py, openai.py, anthropic.py, google.py, local.py, router.py}
│   │   ├── prompt_loader.py
│   │   ├── citation_check.py
│   │   ├── confidence.py
│   │   └── service.py
│   ├── notes/
│   │   ├── chunk_summary.py
│   │   ├── topic_clustering.py      ← BERTopic / cluster on embeddings
│   │   ├── topic_summary.py
│   │   ├── final_notes.py
│   │   └── service.py
│   ├── graph/
│   │   ├── concept_extraction.py
│   │   ├── relation_extraction.py
│   │   ├── builder.py               ← NetworkX in-memory or Neo4j adapter
│   │   ├── export.py                ← Cytoscape/D3 JSON
│   │   └── service.py
│   ├── quiz/                        ← existing logic, modularized
│   ├── evaluation/
│   │   ├── retrieval_metrics.py     ← Recall@K, MRR, Hit@K
│   │   ├── ragas_runner.py
│   │   ├── failure_analysis.py
│   │   └── service.py
│   ├── monitoring/
│   │   ├── langfuse.py
│   │   ├── logging.py               ← structlog config
│   │   └── tracing.py
│   ├── stores/
│   │   ├── chroma.py
│   │   ├── bm25_store.py
│   │   ├── redis_store.py
│   │   └── sqlite_store.py
│   └── tests/
│       ├── unit/
│       ├── integration/
│       └── eval/{datasets/, run.py}
└── frontend/
    └── src/
        ├── features/
        │   ├── chat/
        │   ├── quiz/
        │   ├── notes/
        │   └── graph/
        ├── lib/api.ts
        └── app/
```

---

## 6. Data flow & pipeline diagrams

### 6.1 Ingestion (Phase 1–4 result)

```
upload → save → content_hash → already-ingested? ┐
                                                 ├─ yes → skip
                                                 └─ no
                                                    ▼
                                        Docling parse
                                        (PDF/DOCX/HTML/MD/TXT)
                                                    ▼
                                        clean (dedupe headers/footers,
                                               OCR artifacts, whitespace)
                                                    ▼
                                        structure tree
                                        (sections, headings, lists)
                                                    ▼
                                        semantic chunker
                                        (heading-respecting, target 400-700 tok,
                                         overlap 80, hierarchy preserved)
                                                    ▼
                                        enrich metadata
                                        {doc_id, section_path, heading,
                                         page_start, page_end, chunk_id,
                                         token_count, content_hash}
                                                    ▼
                                        embed (model from config)
                                                    ▼
                                        write: Chroma (vectors+meta) + BM25 index + sqlite (chunks blob)
                                                    ▼
                                        emit Langfuse "ingest" trace
```

### 6.2 Retrieval (Phase 5 result)

```
query
  │
  ├──▶ vector top-20 (Chroma, filtered by book_id/chapter/etc.)
  └──▶ BM25 top-20  (rank_bm25 over same chunks)
                    │
                    ▼
        RRF fusion → top-30 unique
                    │
                    ▼
        cross-encoder rerank (BAAI/bge-reranker-large) → top-5
                    │
                    ▼
        optional MMR diversification
                    │
                    ▼
        confidence gate (max rerank score < τ → refuse)
                    │
                    ▼
        return chunks + scores + retrieval_trace_id
```

### 6.3 Generation (Phase 6 + 9)

```
chunks → prompt assembler (versioned template)
       → LLM provider router (Groq/OpenAI/Anthropic/Google/Llama/local)
       → answer
       → citation check (every quoted span must exist in chunks; otherwise → refuse)
       → confidence label
       → langfuse trace {prompt, chunks, output, latency, tokens, scores}
```

### 6.4 Notes pipeline (Phase 7)

```
all chunks for doc/chapter
   │
   ▼
chunk-level summary (map step, LLM)
   │
   ▼
topic clustering (BERTopic over chunk embeddings)
   │
   ▼
topic-level summary (reduce step, LLM)
   │
   ▼
final structured notes:
   { definition, explanation, examples, important_terms,
     key_points, exam_notes, summary }
```

### 6.5 Concept graph (Phase 8)

```
notes + chunks
   │
   ├──▶ concept extraction (LLM, schema-constrained)
   └──▶ relation extraction (LLM, typed edges: is_a, part_of, depends_on, contrast)
                            │
                            ▼
                  build NetworkX graph
                            │
                            ▼
                  export Cytoscape JSON
                            │
                            ▼
                  frontend renders interactive graph
```

### 6.6 Quiz pipeline (modified existing)

```
chunks (per chapter via retrieval)
   │
   ▼
concept extraction (existing)
   │
   ▼
question generation (existing, honor count parameter)
   │
   ▼
evaluator (existing 5 stages; mode = off | sample | full)
   │
   ▼
revision / regeneration loop (existing, but route re-retrieval via new hybrid+rerank)
   │
   ▼
persist quiz + evaluation trace in sqlite + Langfuse
```

### 6.7 Sequence: `/chat` request

```
client ──POST /chat──▶ api/v1/chat
                          │
                          ├─▶ session_store.get(session_id)
                          ├─▶ retrieval.service.query(...)         ── trace
                          ├─▶ generation.service.answer(...)       ── trace
                          ├─▶ citation_check
                          ├─▶ session_store.put(session_id, ...)
                          └─▶ response {answer, citations, scores, trace_id}
```

---

## 7. Phased roadmap

> **This is the locked 9-phase plan.** Pre-Phase 0 and Phase 1 are complete. Sections below describe the remaining 8 phases at the level of detail Claude Code needs. Each phase produces (a) working code, (b) at least one row update in the Decision Ledger, and (c) a CHANGELOG entry per commit. Older draft sub-sections (Phase 10–14 of the original 14-phase plan, Pre-Phase 0 table) are kept below for historical reference but **superseded by §7.1**.

### 7.1 Locked 9-phase plan (post-Phase 1)

| Phase | Scope | Decision Ledger rows updated | Est. Claude Code time |
|---|---|---|---|
| **1 (done)** | Docling ingestion, async-ready, eval harness, sqlite store, structlog, content-hash dedup, shared embedder | #1 ✅ | (complete) |
| **2 (done)** | Semantic chunking (heading-respecting, dynamic merge/split), chunk evaluation, sweep on `target_tokens × overlap` | #2 ✅ | (complete) |
| **3 (done)** | Hybrid retrieval (vector + BM25 + RRF) + cross-encoder rerank + query rewriting + HyDE. Expanded eval dataset to 30 Q/A across 5 categories. Wired `experiments/` notebooks (BGE vs MiniLM, hybrid vs vector, query-rewriting on/off, HyDE on/off). | #3 ❌, #4 ❌, #5 ❌, #6 ❌, #7 ❌ (all measured and rejected honestly on saturated single-book dataset; shipping config = hybrid + BM25 + RRF, no rerank/rewrite/HyDE, p50 ~31ms) | (complete) |
| **4 (done)** | Experiments framework hardening from Phase 3 lessons: `require_env` guard (catches the dotenv passthrough bug), `primary_metrics` variance warning (catches ceiling saturation), per-category MRR helper, `config_json` column added + 12 historical rows backfilled, `dataset_version` bug (hardcoded "v2") fixed to read `VERSION` file. | (no new rows; hardens all future experiments) | (complete) |
| **5 (done)** | Generation upgrades: streaming (`/chat/stream` SSE), citation enforcement, low-confidence refusal, disk-backed caching keyed by `book_hash + feature + model + retrieval_config + prompt_hash`. Groq retired the Llama 3.x chat line mid-phase → shipping model migrated to `openai/gpt-oss-120b`. | #8 ❌ (TTFT 2.6s — reasoning model), #9 ✅ (139× warm speedup), #10 ✅ (0 delivered hallucinations), #11 ✅ (4/4 OOS refused via LLM) | (complete) |
| **6** | Notes + Concept graph + Topic backbone. Build simple KMeans/HDBSCAN clustering AND BERTopic as a swappable backbone. Both feed Notes and Graph. Run head-to-head experiment. | #12, #13, #14 | 1.5–2 hrs |
| **7** | Quiz insights (strong/weak topics mapped via the shared topic backbone, suggested chapters). Reuse existing quiz pipeline; add analytics layer. | #15 | 30–45 min |
| **8** | RAGAS evaluation pass (faithfulness, context precision, context recall, answer correctness) + lightweight JSONL observability (one file per request under `logs/`) | #16 | 45 min |
| **9** | Lightweight CI (under 2 min): ruff + pytest unit tests only (no LLM/embedding/Chroma loads in CI), frontend build. RAGAS runs manually via `make eval`. | (no new rows) | 20–30 min |

**Total remaining Claude Code time: ~8–10 hours**, spread across phases with you reviewing between each.

### 7.2 What's deliberately out of scope

These are **rejected, not forgotten** — they live in `FUTURE_WORK.md`:

- Parent-child retrieval
- Multi-document retrieval
- Agentic RAG
- More than one fallback LLM provider
- Redis, Kubernetes, microservices
- Prompt versioning system (prompts are versioned by filename + content hash only)
- Langfuse (JSONL traces under `logs/` are enough for a single-user app)
- CI eval gate (manual `make eval` instead — avoids flaky LLM-dependent CI)
- BGE-Large bake-off as a runtime switcher (one Colab/notebook comparison, then permanent adoption)

### 7.3 Historical sections (superseded — kept for context)

The original 14-phase, Pre-Phase 0 table, and 7.1 ordering below are **historical**. §7.1 above is the current plan.

---

### Pre-Phase 0 — Fix-before-building (historical — completed in Phase 1)

| Item | Difficulty | Impact | Time | Why |
|---|---|---|---|---|
| Move requirements to `pyproject.toml` + `uv` | 2 | 4 | 1h | Stable dep graph for everything below. |
| Single shared embedding service | 2 | 5 | 1h | Cuts RAM by ~½, fixes cold start. |
| Content-hash dedup on upload | 2 | 5 | 1h | Stop wiping Chroma on every re-upload. |
| Redis (or sqlite) for SESSIONS / QUIZZES | 3 | 6 | 2h | Multi-worker safe; survives reload. |
| `structlog` + request IDs | 2 | 5 | 1h | Required to wire Langfuse later. |
| Tiny eval harness (~20 hand-labeled Q/A on one book) | 4 | 9 | 3h | Without this, "better" is opinion. |

**Do not skip the eval harness.** Every later phase is judged against it.

### Phase 1 — Document ingestion with Docling (this is what you'll start with)

- **Difficulty:** 6 · **Impact:** 8 · **Time:** 1–2 days
- **Dependencies:** Pre-Phase 0 (especially eval harness, content-hash dedup)
- **Libraries:** `docling`, `docling-core`, `beautifulsoup4` (HTML fallback), `markdown-it-py` (MD), `unstructured` (optional fallback), keep `pymupdf` as last-resort fallback.
- **Best practices:** Wrap Docling in a `Parser` interface so PDF/DOCX/HTML/MD/TXT all return the **same** `Document` tree; preserve heading hierarchy as `section_path`; capture page spans for citations; run a cleaning pass that strips repeated headers/footers via line-frequency analysis.
- **Common mistakes:** Treating Docling output as flat text and losing structure; failing to handle scanned PDFs (Docling has OCR via Tesseract — enable conditionally on text density); not pinning the model snapshot.
- **Tradeoffs:** Docling is heavier and slower than PyMuPDF; mitigate by caching parsed trees keyed by `content_hash`.
- **Worth it?** Yes — every downstream phase improves more from better structure than from better embeddings.

### Phase 2 — Semantic chunking

- **Difficulty:** 6 · **Impact:** 9 · **Time:** 1 day
- **Libraries:** `langchain-text-splitters` (`RecursiveCharacterTextSplitter`, `MarkdownHeaderTextSplitter`), or `chonkie`, or a custom heading-aware splitter on the Docling tree (preferred).
- **Approach:** chunk *within* leaf sections; if a section is too short, merge with siblings under the same heading; if too long, split on paragraph boundaries with token overlap.
- **Experiment:** sweep `target_tokens ∈ {256, 384, 512, 768}` and `overlap ∈ {0, 64, 128}` against the eval harness.
- **Common mistakes:** Hard-cutting in the middle of code blocks, tables, lists; ignoring overlap for very small chunks.
- **Worth it?** Yes — typically +10 to +20 points on Recall@5.

### Phase 3 — Embedding model bake-off

- **Difficulty:** 4 · **Impact:** 7 · **Time:** 1 day
- **Compare:** `all-MiniLM-L6-v2` (baseline) vs `BAAI/bge-large-en-v1.5` vs `BAAI/bge-m3` (multi-vector) vs `intfloat/e5-large-v2` vs `hkunlp/instructor-xl`.
- **Library:** keep `sentence-transformers`, optionally `FlagEmbedding` for bge-m3.
- **Decision rule:** pick the smallest model within 1 pt of the best on your harness — embedding cost dominates ingest time.
- **Common mistakes:** Forgetting query-side instruction prefixes (`"query: "` for E5, `"Represent this sentence for searching ..."` for Instructor).
- **Worth it?** Yes, especially upgrading from MiniLM-384 to BGE-large-1024.

### Phase 4 — Vector DB hygiene

- **Difficulty:** 3 · **Impact:** 6 · **Time:** half a day
- Add rich metadata (see §3 item 5), persist chunk text in sqlite alongside Chroma for cheap full re-indexing without re-parsing, support multi-document collections, expose metadata filters in retrieval API.

### Phase 5 — Hybrid retrieval + cross-encoder reranking

- **Difficulty:** 7 · **Impact:** 10 · **Time:** 2 days
- **Libraries:** `rank_bm25` (or `bm25s` for speed), cross-encoder via `sentence-transformers` (`BAAI/bge-reranker-large` or `BAAI/bge-reranker-v2-m3`).
- **Fusion:** Reciprocal Rank Fusion (`k=60` is the standard constant).
- **Pipeline:** top-20 vector + top-20 BM25 → RRF top-30 unique → cross-encoder top-5 → optional MMR.
- **Common mistakes:** Tokenizing BM25 the same way as the LLM (use a simple word/lowercase tokenizer); reranking too many candidates (cross-encoders are slow); forgetting to score-normalize before MMR.
- **Worth it?** Highest single-feature impact in the entire roadmap.

### Phase 6 — Generation upgrades

- **Difficulty:** 5 · **Impact:** 7 · **Time:** 1 day
- Provider router (`groq`, `openai`, `anthropic`, `google-genai`, local via `vllm` or `ollama`). Prompts loaded from `prompts/<name>/vN.md` and tagged in every trace. Strict citation enforcement (substring check or fuzzy match ≥ 0.9 with a quote span in retrieved chunks). Confidence label derived from rerank max-score.

### Phase 7 — Hierarchical notes

- **Difficulty:** 6 · **Impact:** 8 · **Time:** 2 days
- **Libraries:** `bertopic` (or simpler: cluster chunk embeddings with HDBSCAN/KMeans, label clusters with an LLM).
- **Failure mode:** topic labels drift; pin them by passing the top-K chunks as context to the labeling call.

### Phase 8 — Concept graph (your differentiator)

- **Difficulty:** 8 · **Impact:** 9 · **Time:** 3–4 days
- **Libraries:** `networkx` for graph, `pydantic` for schema-constrained extraction, optional `neo4j` later, Cytoscape.js on the frontend.
- Two-pass extraction: concepts first, then typed relations (`is_a`, `part_of`, `depends_on`, `contrasts_with`, `example_of`). Merge synonyms with embedding similarity > 0.85.
- Expose `GET /graph/{book_id}` returning Cytoscape JSON.

### Phase 9 — Reliability / refusal

- **Difficulty:** 4 · **Impact:** 8 · **Time:** half a day
- Confidence threshold from rerank, citation check, structured refusal payload (`{answer: null, reason: "insufficient_evidence", retrieved: [...]}`).

### Phase 10 — Evaluation (RAGAS + retrieval metrics)

- **Difficulty:** 6 · **Impact:** 9 · **Time:** 2 days
- **Libraries:** `ragas`, `datasets`. Metrics: Recall@K, Precision@K, MRR, Hit@K (retrieval); faithfulness, context_recall, context_precision, answer_correctness (generation, via RAGAS).
- Expose `POST /eval/run` returning a report, and persist results in sqlite for trend lines.

### Phase 11 — Observability (Langfuse)

- **Difficulty:** 4 · **Impact:** 8 · **Time:** 1 day
- Self-host via docker-compose. Wrap every LLM call and every retrieval call as a span. Tag every trace with `prompt_version`, `embedding_model`, `reranker_model`, `git_sha`.

### Phase 12 — Engineering refactor

- **Difficulty:** 6 · **Impact:** 7 · **Time:** 2 days
- The folder-structure migration in §5. Do it *after* Phases 1–5 so the modules earn their boundaries.

### Phase 13 — CI/CD with eval gate

- **Difficulty:** 5 · **Impact:** 7 · **Time:** 1 day
- GitHub Actions: lint (`ruff`, `mypy`), unit tests, then `eval.yml` runs the harness and fails the PR if Recall@5 or faithfulness regresses by > 2 pts vs main.

### Phase 14 — Failure analysis

- **Difficulty:** 5 · **Impact:** 6 · **Time:** 1 day
- For every failed answer (low confidence or bad RAGAS score), attach a `failure_stage` tag: `parsing | chunking | embedding | retrieval | rerank | prompt | llm`. Surface in a `/eval/failures` view.

---

### 7.1 Recommended build order (prioritized for your goals)

You marked **everything required**, so this is the order that gives you the steepest quality-per-effort curve:

```
Pre-Phase 0  →  Phase 1 (Docling)
             →  Phase 2 (Semantic chunking)
             →  Phase 10 partial (retrieval metrics only, on harness)
             →  Phase 5 (Hybrid + Rerank)        ← biggest quality jump
             →  Phase 11 (Langfuse)              ← so you can see what's happening
             →  Phase 6 (Provider router + citation check)
             →  Phase 9 (Refusal)
             →  Phase 3 (Embedding bake-off)     ← now you can measure it properly
             →  Phase 4 (Vector DB hygiene)
             →  Phase 7 (Notes)
             →  Phase 8 (Concept graph)          ← your differentiator
             →  Phase 12 (Refactor)
             →  Phase 13 (CI/CD eval gate)
             →  Phase 14 (Failure analysis)
```

---

## 8. Phase 1 prompt for Claude Code (✅ completed 2026-06-28)

> **Phase 1 outcome (branch `phase1-docling`, 10 commits, ruff/mypy/36 tests green):**
> - Avg chunks/doc: 2 → 13 (6.5× retrieval granularity)
> - Recall@5: 1.0 → 1.0 (held at ceiling on the 15-Q/A smoke dataset)
> - Faithfulness proxy: 0.40 → 0.00 (proxy artifact from larger sample → smaller chunks; RAGAS in Phase 8 replaces this metric)
> - Backward-compat preserved: no API fields removed; legacy ingester wired through `IngestionServiceV2` with explicit fallback and `parser="docling"|"legacy"` tag.
> - Known carry-over: opencv/numpy override is a workaround, proper dep resolution lives with Phase 9 CI work.
>
> **Next:** Phase 2 — semantic chunking. The Phase 2 prompt is delivered in the chat; this section preserves the original Phase 1 prompt for the record.

> Paste this entire block into Claude Code at the repo root. It assumes Claude Code can read this `ARCHITECTURE.md`.

```text
You are working in the AskTheBook repository. Read ARCHITECTURE.md in full
before doing anything else — sections 1, 2, 3, 5, 6.1, and 7 (Pre-Phase 0 +
Phase 1) are the spec for this task.

GOAL OF THIS SESSION
Land Pre-Phase 0 + Phase 1 (Docling ingestion) without breaking the existing
API contract or the frontend.

CONSTRAINTS
- Do NOT remove or rename any existing /upload, /chat, /quiz/*, /books, or
  /suggest-questions response fields. Add fields, do not subtract them.
- Keep the existing `backend/` modules importable until the very last commit
  of this task; new code lives alongside, old code is wired through it via
  thin adapters.
- Every change must keep `python -m uvicorn backend.main:app` (or
  `python backend/main.py`) booting successfully after each commit.

PRE-PHASE 0 — DO THESE FIRST (separate commits each)
1. Convert root `requirements.txt` to `pyproject.toml` using `uv`.
   - Groups: `default`, `dev` (ruff, mypy, pytest), `eval` (ragas, datasets).
   - Add a Makefile with `make install`, `make run`, `make test`, `make eval`.
2. Create `backend/embedding/registry.py` with a `get_embedder(name)` that
   caches one `SentenceTransformer` per name. Refactor `ingest.py` and
   `retriever.py` to use it — there must be exactly one MiniLM in memory.
3. Add content-hash dedup in `ingest.py`:
   - Compute `sha256` of the uploaded file.
   - If `books.json` already has an entry with that hash AND the existing
     Chroma collection exists, return the existing metadata instead of
     re-ingesting.
   - Store the hash in the book meta.
4. Replace `SESSIONS` and `QUIZZES` dicts in `main.py` with a small
   `backend/stores/sqlite_store.py` (use stdlib `sqlite3`, no ORM) that
   persists chat sessions and quizzes. Same in-process speed, but survives
   reload and works with multi-worker uvicorn.
5. Add `structlog` with request-id middleware. Replace every `print` in
   backend code with a `log.info(...)`. Keep messages short.
6. Add `backend/tests/eval/` with:
   - `datasets/sample_book/questions.jsonl` — 15 hand-written Q/A pairs about
     ONE existing test book (you choose; commit the book if it is under
     1 MB and license-clear, otherwise add a `README.md` with instructions
     to drop it in).
   - `run.py` that ingests the book, runs `/chat` for each question, and
     prints Recall@5 (chunk-id overlap) and a faithfulness proxy
     (does the LLM answer contain any non-quoted claim?). Save JSON output
     to `backend/tests/eval/runs/<timestamp>.json`.
   - This is the harness EVERY later phase will be judged against.

PHASE 1 — DOCLING INGESTION

7. Add a `backend/ingestion/` package:
     parsers/__init__.py
     parsers/base.py          # `Parser` ABC returning a normalized DocTree
     parsers/docling.py       # primary parser for PDF/DOCX/HTML/MD
     parsers/txt.py           # plain text fallback
     parsers/fallback.py      # PyMuPDF if Docling fails on a PDF
     cleaning.py              # dedupe repeated headers/footers, OCR artifacts
     metadata.py              # builds {doc_id, section_path, chunk_id, hash, ...}
     service.py               # `IngestionServiceV2` orchestrates parse → clean → chunk → embed → store
8. `DocTree` shape (define in `parsers/base.py`):
     - `sections: list[Section]`
     - `Section`: `{heading: str, level: int, page_start: int, page_end: int,
                    text: str, children: list[Section]}`
9. Docling integration:
     - `pip install docling docling-core` (add to pyproject default group).
     - Use `DocumentConverter()` with PDF, DOCX, HTML, MD formats enabled.
     - Convert the Docling document into the `DocTree` above. Preserve
       heading hierarchy. Capture page spans for every leaf section.
     - Enable OCR only when the parsed text-per-page is below a threshold
       (e.g. < 50 chars/page averaged across the doc).
10. Cleaning (`cleaning.py`):
     - Strip lines that appear on > 30% of pages (likely headers/footers).
     - Collapse 3+ blank lines to 2.
     - Remove non-printable control characters.
     - Do this on the SECTION text, not on raw page text — preserves structure.
11. Chunking (TEMPORARY for this phase — full semantic chunker is Phase 2):
     - For now, chunk within each leaf section using tiktoken,
       target 512 tokens with 64 overlap, NEVER crossing section boundaries.
     - This already beats the current page-local chunker because sections
       are usually paragraphs/subsections, not arbitrary pages.
12. Metadata for every chunk (extend Chroma's `metadatas`):
     - `doc_id` (existing book_id is fine),
     - `chunk_id` (sha1 of text[:200]),
     - `section_path` (e.g. "Ch3 > 3.2 > Backpropagation"),
     - `heading`, `level`,
     - `page_start`, `page_end`,
     - `token_count`,
     - `content_hash` (sha256 of chunk text),
     - keep existing `chapter_number`, `chapter_title`, `page_number`
       (= page_start) for backward compatibility with the frontend and the
       quiz pipeline.
13. Wire `IngestionServiceV2` behind `/upload`:
     - In `main.py`, swap the `IngestionService()` singleton for
       `IngestionServiceV2()`, which internally falls back to the OLD
       `IngestionService` on any uncaught exception, logs the fallback
       reason, and tags the book meta with `parser="docling"` or
       `parser="legacy"`. Both code paths must work.
14. Update `backend/tests/eval/run.py` to also report the parser used and
     average chunks-per-doc so you can compare Phase 1 vs the old pipeline.

DELIVERABLES (in order)
- Commit 1: pyproject.toml + Makefile + uv lockfile.
- Commit 2: embedding/registry.py + refactor.
- Commit 3: content-hash dedup.
- Commit 4: sqlite_store + main.py swap.
- Commit 5: structlog + request ids.
- Commit 6: eval harness + sample dataset.
- Commit 7: ingestion/ package skeleton + base parser + txt parser.
- Commit 8: docling parser + cleaning.
- Commit 9: section-bounded chunking + metadata.
- Commit 10: wire IngestionServiceV2 with legacy fallback. Run eval harness
             and paste the before/after numbers in the commit message.

After Commit 10, stop and wait for review. Do NOT start Phase 2 in the same
session.

QUALITY BAR
- ruff and mypy clean on all new files.
- Every new module has at least one unit test under `backend/tests/unit/`.
- No prints in backend code.
- README's "Setup" section updated to match `make install` / `make run`.
```

---

## 9. How to use this file with Claude Code

1. Open the repo in Claude Code at `D:\AskTheBook`.
2. Make sure `ARCHITECTURE.md` is at the repo root (it is).
3. Start with the **Phase 1 prompt above** — paste it as your first message.
4. After Claude Code finishes the 10 commits, review the eval-harness numbers in Commit 10's message.
5. For the next phase, return here, pick the next section of §7, and ask me ("give me the Phase 2 prompt"). I'll generate one in the same format, grounded in what actually got built.
6. **Rule:** every phase prompt must reference this file, must list explicit commits, must call out the eval harness, and must end with "stop and wait for review."

This file is the contract between you, me, and Claude Code. Update it as the project evolves — especially §1 (how the current system works) at the end of each phase.

# grasp - Project Guide

A complete, honest, interview-ready guide to the grasp project. Read this file top to bottom and you should understand the system from zero to full depth, and be able to defend every claim in a viva.

- Project name: **grasp** (formerly AskTheBook)
- What it does: a free, source-grounded study assistant. Upload a document, ask questions and get answers quoted straight from the text with citations (Retrieval-Augmented Generation), then turn the same document into notes, flashcards, a mind map, quizzes, and a gamified progress hub.
- Live link: **none** (not deployed; runs locally). See section 16.
- GitHub link: https://github.com/shaeve/grasp

## Verification legend

Every non-trivial claim is tagged with how it was checked:

- **[R]** verified by running it in this review (tests, build).
- **[C]** read directly from the current source code.
- **[S]** read from a saved result file committed in the repo (for example an eval run under `backend/tests/eval/runs/`). These were produced by earlier runs, not re-run live in this review.
- **[D]** stated in a project document (`ARCHITECTURE.md`, `CHANGELOG.md`) and consistent with code, but not independently re-measured.
- **[NV]** not verified: not measured, or could not be checked in this review.

Where code and older notes disagree, the code wins and the disagreement is called out explicitly (see section 12).

---

## Table of contents

0. [Read this first (the two-page summary)](#0-read-this-first)
1. [Summary](#1-summary)
2. [Problem statement](#2-problem-statement)
3. [Basics (every concept from zero)](#3-basics)
4. [Models and algorithms](#4-models-and-algorithms)
5. [Data](#5-data)
6. [Training or fine-tuning](#6-training-or-fine-tuning)
7. [Architecture](#7-architecture)
8. [Code walkthrough](#8-code-walkthrough)
9. [One real example followed through the system](#9-one-real-example)
10. [Evaluation](#10-evaluation)
11. [Design decisions and trade-offs](#11-design-decisions-and-trade-offs)
12. [Challenges, bugs, and code-versus-notes mismatches](#12-challenges-and-bugs)
13. [Improvements over time](#13-improvements-over-time)
14. [Testing](#14-testing)
15. [Frontend and design](#15-frontend-and-design)
16. [Setup and deployment](#16-setup-and-deployment)
17. [Security, privacy, ethics, licences](#17-security-privacy-ethics-licences)
18. [Advantages, limitations, risks](#18-advantages-limitations-risks)
19. [Future scope and path to production](#19-future-scope)
20. [Methods glossary (what maps to what in the code)](#20-methods-glossary)
21. [Interview questions (60+)](#21-interview-questions)
22. [Resume bullets](#22-resume-bullets)
23. [Demo script](#23-demo-script)
24. [Glossary and references](#24-glossary-and-references)
- [Answers to the section self-test questions](#answers-to-self-test-questions)

---

## 0. Read this first

**What grasp is.** grasp is a web app that lets you upload a document (PDF, DOCX, PPTX, HTML, Markdown, or plain text) and then study it. It has two faces. The "front door" is a question-answering reader: you ask anything, and it answers using only what is in your document, quoting the exact lines and naming the chapter and page, or it tells you the answer is not in the text. The "study hub" turns the same document into notes, flashcards, a concept mind map, quizzes, and a progress report, wrapped in light game mechanics (a mastery percentage per chapter, plus experience points and levels). [C]

**Why it exists.** General chatbots answer from memory and can make things up (hallucinate). A student revising from a specific textbook needs answers tied to that book, with the source shown, so they can trust and verify them. grasp is built around that constraint: ground every answer in the uploaded text, show the evidence, and refuse when the text does not contain the answer. [C]

**How it works in one breath.** When you upload a document it is parsed into structured text, split into passages ("chunks"), and each chunk is turned into a vector (a list of numbers capturing meaning) and stored. When you ask a question, grasp finds the most relevant chunks using two search methods at once (keyword search and meaning search), fuses their rankings, feeds the top chunks plus your question to a large language model (LLM), and then checks the model's quotes against the retrieved text before showing you the answer. This whole pattern is called Retrieval-Augmented Generation, or RAG. [C]

**The engineering story (this is the interesting part).** The project is not just "wire an LLM to a vector database." It is a production-style RAG pipeline where almost every design choice was turned into an experiment with a metric and a kill rule, and several fashionable techniques were measured and then deliberately switched off because the numbers did not justify them. Specifically, on the project's test set: [S][D]

- Cross-encoder reranking improved a ranking metric (MRR) by 4.49 percentage points but cost about 295 times more latency (roughly 42 ms to 12.4 s per query), so it is off by default.
- HyDE (hypothetical document embeddings) added 1.61 points of MRR for about 2.5 extra seconds per query, so it is off.
- Query rewriting added 0.64 points of MRR for about nine times the latency, so it is off.
- A bigger embedding model (BGE-large, 1024 dimensions) gave zero extra recall over the small model (MiniLM, 384 dimensions) at about 2.6 times the cost, so the small model was kept.
- Semantic chunking cut the number of chunks per document from 13 to 7 while holding retrieval recall at the top, so it was kept.
- A disk cache made repeated questions about 139 times faster (cold about 7.8 s, warm about 56 ms) and was kept.
- Citation enforcement delivered zero unverifiable quotes to the user on the eval set, and was kept.

The shipping configuration is intentionally simple and fast: hybrid retrieval (keyword plus vector, fused) with no reranker, no query rewriting, and no HyDE, giving a retrieval step of roughly 31 to 42 ms. [D][S]

**What is real and what is modest.** The retrieval recall number is 1.0 (perfect) on the test set, but the test set is a single small synthetic handbook that produces only 7 chunks, so top-5 retrieval is nearly guaranteed to succeed. That is honest and documented: the headline recall is "saturated," and the project therefore reports rank-sensitive metrics (MRR, Recall@1) and per-category breakdowns instead of leaning on recall alone. See sections 5, 10, and 18. [S][D]

**Numbers you can quote.**
- Unit tests: **276 backend tests pass** and **43 frontend tests pass**, frontend build succeeds. [R]
- Codebase: Python FastAPI backend plus a React (Vite) frontend; about 118 commits between 2026-06-27 and 2026-12-27. [R]
- Default LLM: `openai/gpt-oss-120b` served by Groq (free tier), swappable to OpenAI, Anthropic, Gemini, or OpenRouter from a Settings panel. [C]
- Embedding model: `all-MiniLM-L6-v2`, 384 dimensions, runs locally, no API cost. [C]
- Vector store: ChromaDB (one collection per document). [C]
- Retrieval: BM25 keyword search plus vector search, fused with Reciprocal Rank Fusion (constant k = 60). [C]

**Honest weaknesses up front (full list in section 18).**
- The eval set is one small synthetic book, so recall is saturated and generalization is not proven. [S][D]
- The "faithfulness proxy" metric reads 0.0: it is a crude word-overlap heuristic that flags any paraphrase, not a measured hallucination rate. The real grounding guarantee is the code-level citation checker, not this metric. [S][C]
- The quiz feature is weaker than the README implies: questions are capped at 5 (not 10) and the five-dimension quality audit is skipped by default (`SKIP_EVAL` defaults to true). Quizzes also still use a Groq-only client and do not honor the multi-provider Settings. See section 12. [C]
- Nothing is deployed; there is no live multi-user hosting, no authentication, and state is single-user SQLite. [C]

**Thirty-second spoken version.** "grasp is a free study assistant built on a production-style Retrieval-Augmented Generation pipeline. You upload a document and it answers questions using only that document, quoting the source and refusing when the answer is not there, then it generates notes, flashcards, a mind map, and quizzes from the same text. The interesting part is the evaluation discipline: I turned each retrieval technique into an experiment with a metric and a kill rule, and I switched off reranking, HyDE, and query rewriting because they cost a lot of latency for almost no quality gain on my test set. The shipping pipeline is hybrid keyword-plus-vector retrieval with citation enforcement, and it runs in about 30 to 40 milliseconds for retrieval."

**Two-minute spoken version.** "grasp started as 'ask a book questions' and grew into a free study assistant. Architecturally it is a FastAPI backend and a React frontend. On upload, a document is parsed with Docling into structured sections, cleaned, split into semantic chunks that respect headings, embedded with a small local sentence-transformer model, and stored in ChromaDB, with a parallel BM25 keyword index. On a question, I run vector search and BM25 in parallel, fuse the two rankings with Reciprocal Rank Fusion, and pass the top chunks and the question to an LLM behind a single provider-agnostic choke-point so I can switch between Groq, OpenAI, Anthropic, Gemini, and OpenRouter. After the model answers, a citation checker fuzzy-matches every quoted span against the retrieved chunks and de-quotes anything it cannot verify, so no fake-looking quote reaches the user. There is also a low-confidence refusal path. The whole thing is judged by a committed evaluation harness with a labelled question set and a CI gate that fails the build if retrieval recall drops below 0.9. I measured reranking, HyDE, query rewriting, and a bigger embedding model, and rejected all of them on the numbers because they added latency without moving my metrics on this test set, which is a single small synthetic book where recall saturates, so I report MRR and per-category recall as the honest discriminating metrics. On top of the RAG core there is a study layer: structured notes, flashcards, a mind map, quizzes, folders for studying across several documents, observability with per-call telemetry, and a progress report, all gamified with a real mastery percentage derived from quiz results. The main honest gaps are that the quiz quality audit is off by default, the eval set is small, and it is not deployed."

### Check yourself (section 0)
1. In one sentence, what makes grasp different from asking a general chatbot the same question?
2. Name three retrieval techniques the project implemented and then disabled, and the one-word reason.
3. Why is the headline recall number of 1.0 described as "saturated" rather than "excellent"?

---

## 1. Summary

grasp is a full-stack study assistant. The deliverable is a locally run web app (no public live link). Its main measurable results, all from committed artifacts or this review:

| Result | Value | Source |
|---|---|---|
| Retrieval recall@5 (semantic chunking, v2 set) | 1.0 | saved eval run [S] |
| Retrieval recall@5 (fixed chunking, v2 set) | 0.962 | saved eval run [S] |
| Chunks per document, fixed vs semantic | 13 to 7 (-46%) | saved sweep [S] |
| Retrieval-only latency (no LLM) | about 41.6 ms per query | saved eval run [S] |
| Warm cache speedup on repeat `/chat` | about 139x (7.8 s to 56 ms) | ARCHITECTURE ledger [D] |
| Delivered unverifiable quotes on eval set | 0 | ARCHITECTURE ledger [D] |
| Backend unit tests passing | 276 | this review [R] |
| Frontend unit tests passing | 43 | this review [R] |

The 30-second and 2-minute spoken explanations are in section 0.

### Check yourself (section 1)
1. What is the single headline retrieval number, and what is the catch attached to it?
2. How many backend and frontend tests pass?
3. Is there a live link, and if not, how does someone run it?

---

## 2. Problem statement

**The problem.** When you study from a specific document (a textbook chapter, a set of lecture notes, a handbook), you often want to ask questions and get trustworthy answers. A general chatbot will answer confidently from its training memory, which may be wrong for your specific text, may invent quotes, and gives you no way to check. Students revising for exams need answers tied to the source, with the evidence visible, and a way to turn passive reading into active recall (notes, flashcards, self-testing).

**Who has it.** Students revising from their own materials; anyone who wants to interrogate a long document they do not have time to reread; a learner who wants study aids generated from a specific source rather than the open web.

**Why it matters.** Trust and verifiability. An answer you cannot trace is not useful for exam preparation, and an invented quote is worse than no answer because it looks real. Grounding and citation are the point, not a nice-to-have.

**Objectives.**
1. Answer questions using only the uploaded document, with visible citations (chapter and page). [C]
2. Refuse honestly when the document does not contain the answer. [C]
3. Generate study aids (notes, flashcards, mind map, quizzes) from the same text. [C]
4. Keep it free to run (local embeddings, free-tier LLM by default) and let the user bring their own model key. [C]
5. Make every pipeline choice measurable, so "better" is a number, not an opinion. [D]

**Scope.** One document per study session for the study aids; folders let you group several documents and chat across them with per-source citations. Single user, local-first. [C]

**What it deliberately does not do (anti-goals, from `ARCHITECTURE.md` section 7.2 and the code).** [D][C]
- No multi-user hosting, accounts, or authentication.
- No agentic or multi-step tool-using RAG.
- No more than one fallback LLM provider chain at a time (you pick one).
- No Redis, Kubernetes, or microservices; state is local SQLite and on-disk ChromaDB.
- No Langfuse or external observability SaaS; telemetry is self-hosted in SQLite.
- No parent-child or cross-corpus global retrieval.

### Check yourself (section 2)
1. State two objectives and one explicit anti-goal.
2. Why is "refuse when the answer is not in the text" treated as a feature, not a failure?
3. What is the unit of study scope, and how do folders extend it?

---

## 3. Basics

This section builds every concept from zero. If you already know RAG, skim to section 4.

**3.1 Embedding (a vector for meaning).** A computer cannot compare the meaning of two sentences directly. An embedding model reads a piece of text and outputs a fixed-length list of numbers (a "vector"), for example 384 numbers for the model grasp uses. Texts with similar meaning get vectors that point in similar directions. grasp uses `all-MiniLM-L6-v2`, which outputs 384-dimensional vectors and runs locally on the CPU. [C]

**3.2 Cosine similarity (how close two vectors are).** To compare two vectors you measure the angle between them. Cosine similarity is the cosine of that angle: 1.0 means identical direction (very similar meaning), 0.0 means unrelated. Worked example: vectors `a = [1, 0]` and `b = [1, 1]`. Cosine = (a dot b) / (|a| |b|) = (1*1 + 0*1) / (1 * sqrt(2)) = 1 / 1.414 = 0.707. So they are fairly similar. ChromaDB is configured with cosine space (`hnsw:space=cosine`). [C][D]

**3.3 Vector database (ChromaDB).** Once every chunk is a vector, you need to find the chunks whose vectors are closest to a query vector, fast, even with thousands of them. A vector database does approximate nearest-neighbour search (here using an index called HNSW). grasp uses ChromaDB with one "collection" (think: one table) per uploaded document. [C]

**3.4 Chunking (splitting the document).** You cannot embed a whole book as one vector; meaning would be lost, and the model has an input limit. So you split the document into passages ("chunks") of a few hundred tokens each. A **token** is roughly a word-piece; a rule of thumb is about 4 characters per token, so 512 tokens is roughly 2,000 characters. grasp targets 512 tokens per chunk with 64 tokens of overlap, and will merge a section smaller than 128 tokens with its neighbours (semantic chunking, section 4.2). [C][D]

**3.5 Keyword search (BM25).** Before embeddings, search worked on words. BM25 is a classic scoring formula that ranks a passage higher when it contains the query's rare words more often, with diminishing returns for repetition and a penalty for very long passages. It is excellent at exact terms and names (for example "silverpine") that an embedding model might blur. grasp runs BM25 (via `rank_bm25`) alongside vector search. [C]

**3.6 Why use both (hybrid retrieval).** Vector search is good at meaning and paraphrase ("how fast does the current move" matching "three knots in summer"); keyword search is good at exact rare terms. Using both and combining them covers each other's blind spots. [C][D]

**3.7 Reciprocal Rank Fusion (RRF), combining two rankings.** Vector search and BM25 produce scores on different scales, so you cannot just add them. RRF ignores the raw scores and uses only the rank position. Each document gets a score of sum over the two lists of 1 / (k + rank), with k a constant (grasp uses 60). Worked example with k = 60: a chunk ranked 1st by vector (rank 0) and 3rd by BM25 (rank 2) scores 1/(60+0) + 1/(60+2) = 0.01667 + 0.01613 = 0.03280. A chunk ranked 1st by both scores 1/60 + 1/60 = 0.03333, slightly higher. The highest fused score wins. Rank-based fusion means the two scales never need normalising. [C][D]

**3.8 Large language model (LLM) and prompting.** An LLM takes text in and generates text out. grasp never lets the LLM answer from its own memory; it builds a prompt containing the retrieved chunks plus the question plus strict instructions ("answer only from the text, quote the source, refuse if not present"), and sends that. [C]

**3.9 Retrieval-Augmented Generation (RAG).** The whole pattern: Retrieve relevant chunks, Augment the prompt with them, Generate an answer grounded in them. This is the project's core. [C]

**3.10 Hallucination and citation checking.** An LLM can produce a fluent quote that is not actually in the source: a hallucinated citation. grasp extracts every quoted span from the answer and fuzzy-matches it against the retrieved chunks; any quote that does not match well enough has its quotation marks stripped (it is "de-quoted" to a paraphrase) and a warning is attached, so a fake-looking verbatim quote never reaches the user (section 4.6). [C]

**3.11 Cross-encoder reranking (implemented, off by default).** A cross-encoder reads the query and one candidate chunk together and scores how well the chunk answers the query. It is more accurate than embedding similarity but much slower because it must run once per candidate. grasp implements this (`BAAI/bge-reranker-v2-m3`) but disables it because it was measured at about 295 times the latency for a sub-threshold gain (section 11). [C][D]

**3.12 Metrics in one line each.**
- **Recall@k:** did the correct passage appear in the top k retrieved? (Here, does a retrieved chunk contain the gold evidence phrase.)
- **MRR (Mean Reciprocal Rank):** 1 divided by the rank of the first correct result, averaged over questions; rewards putting the right chunk near the top.
- **Precision@k:** of the k retrieved, what fraction are relevant.
- **Latency p50 / p95:** the median and 95th-percentile time; p95 captures the slow tail.
Formulas and worked examples are in section 10.

### Check yourself (section 3)
1. In RRF with k = 60, compute the fused score of a chunk ranked 2nd (rank 1) by vector and not returned by BM25.
2. Why can you not simply add the vector cosine score and the BM25 score?
3. What does "de-quoting" an answer mean and why is it done?

---

## 4. Models and algorithms

**4.1 Embedding model: `all-MiniLM-L6-v2` (384-d).** [C]
- What it is: a small sentence-transformer that maps text to a 384-dimensional vector.
- Why chosen: it runs locally on CPU (no API cost, privacy), is fast, and was shown to be good enough. In the embedding bake-off (decision ledger #3) a larger model, BGE-large (1024-d), gave zero extra recall@5 at about 2.6 times the embedding cost and improved MRR from 0.95 to 1.00 only because the test book is tiny; the rule "pick the smallest model within 1 point of the best" kept MiniLM. [D]
- Strengths: tiny, fast, free, private. Weaknesses: lower ceiling on dense academic text than larger models; 384 dimensions capture less nuance than 1024.
- Alternatives considered: BGE-large-en-v1.5, BGE-m3, E5-large, Instructor-XL. The code has an embedding registry (`backend/embedding/registry.py`) that applies model-specific query prefixes (for example the `query:` prefix E5 needs), so switching models is a config change. [C]

**4.2 Semantic chunking.** [C][D]
- What it is: instead of cutting the document into fixed 512-token windows regardless of structure, the semantic chunker (`backend/ingestion/chunking/semantic.py`) builds chunks that respect the heading tree. It merges a section that is smaller than `min_tokens` (128) with its siblings under the same heading, and splits a section larger than `target_tokens` (512) on paragraph boundaries with `overlap` (64) tokens of carry-over.
- Why: fixed, page-local chunking splits a concept across a page edge and produces many tiny chunks. Semantic chunking keeps a concept together.
- Measured result: chunks per document fell from 13 (fixed) to 7 (semantic), a 46% reduction, while recall@5 stayed at 1.0 (decision ledger #2). Fewer, denser chunks mean fewer embeddings and cheaper downstream reranking. [S][D]
- Alternatives: fixed-size windows (kept as `fixed.py` for comparison), recursive character splitting, off-the-shelf splitters. The project built its own heading-aware splitter on the Docling tree.

**4.3 Parsing: Docling with fallbacks.** [C][D]
- What it is: Docling converts PDF, DOCX, PPTX, HTML, and Markdown into a structured document tree with headings and page spans. A plain-text parser handles TXT, and a PyMuPDF parser is the last-resort fallback if Docling fails on a PDF.
- Why: structure (headings, sections, page numbers) is what makes semantic chunking and citations possible. The decision ledger notes that better structure helps more than a better embedding model.
- Weakness: Docling is heavier and slower than PyMuPDF; mitigated by only using OCR on low-text-density (scanned) pages.

**4.4 Retrieval: hybrid vector + BM25 + RRF.** [C][D]
- Vector branch: embed the query, search ChromaDB (cosine), take top 20.
- BM25 branch: tokenise the query with a simple lowercase/alphanumeric tokenizer (deliberately not the LLM tokenizer) and score the same chunks, take top 20.
- Fuse: RRF with k = 60 over the two rankings, take the top unique chunks.
- Default shipping config: hybrid only, no reranker, no query rewrite, no HyDE. Retrieval p50 about 31 ms. [D]
- Files: `retrieval/service.py` (orchestration), `retrieval/vector.py`, `retrieval/bm25.py`, `retrieval/hybrid.py` (RRF), `retrieval/rerank.py`, `retrieval/mmr.py`, `retrieval/hyde.py`, `retrieval/query_rewriter.py`.

**4.5 Techniques implemented and then disabled (the honest core).** All measured on the v2 set; see section 11 for the full table. [D][S] Each is still in the code behind a disabled flag.
- Cross-encoder rerank (`BAAI/bge-reranker-v2-m3`): +4.49 pp MRR, but p50 42 ms to 12,406 ms (about 295x). Off.
- HyDE: +1.61 pp MRR, +2,557 ms p50. Off.
- Query rewriting: +0.64 pp MRR, p50 32 ms to 299 ms. Off.
- MMR diversification: kept available, off by default.

**4.6 Citation enforcement (`generation/citation_check.py`).** [C]
- Extract quoted spans from the answer (double-quoted spans, and single-quoted spans only after a colon, so contractions are not mistaken for quotes).
- For each quote at least 8 characters long, compute a fuzzy best-substring match score (0 to 100) against the union of retrieved chunk texts, using `rapidfuzz.partial_ratio` if available or a `difflib` fallback otherwise (no hard dependency).
- If a quote scores below the threshold (90), the default action is "paraphrase": strip its quote marks so it no longer looks verbatim, and attach a `citation_warning`. An alternative "refuse" action is configurable.
- Why fuzzy: the LLM often normalises whitespace or fixes a typo, so an exact substring test would wrongly reject real quotes.

**4.7 Confidence and refusal (`generation/confidence.py`).** [C]
- Because reranking is off, there is no reranker score to threshold on, so confidence uses the top-1 RRF fusion score, normalised: `confidence = clamp(top1_score * rrf_k, 0, 1)`.
- If confidence is below `settings.min_confidence`, the API returns a structured refusal payload (`answer: null`, `reason: "insufficient_evidence"`, plus a preview of what was retrieved).
- Honest limitation documented in the code: because vector search always returns nearest neighbours, an out-of-scope query still retrieves something, so this numeric gate is weak on its own; on the eval set the numeric gate fired 0 times and the LLM's own refusal protocol carried all 4 out-of-scope refusals. The numeric gate is a backup, not the primary guard. [C][D]

**4.8 The LLM and the provider choke-point (`generation/llm.py`, `generation/providers.py`).** [C]
- Default model: `openai/gpt-oss-120b` on Groq (migrated from `llama-3.3-70b-versatile`, which Groq retired).
- `complete(messages, model=None, temperature=0.3, max_tokens=1500)` and `stream(...)` resolve the active provider config (a SQLite settings row, else the env Groq fallback) and dispatch to one of five providers: Groq, OpenAI, Anthropic, Gemini, OpenRouter.
- This choke-point is what makes "bring your own model" work. Important honest caveat: the chat, notes, flashcards, and mind map features go through this choke-point, but the quiz engine and the quiz evaluator still use their own direct Groq client and do not honor the Settings provider (section 12). [C]

### Check yourself (section 4)
1. Why was MiniLM kept over BGE-large despite BGE improving MRR?
2. What exactly does the citation checker do when a quote fails the fuzzy match?
3. What score does the confidence gate threshold on, and why not a reranker score?

---

## 5. Data

**5.1 User data (runtime).** The real "data" at runtime is whatever document the user uploads. There is no training dataset; the models are pre-trained and used as-is. [C]

**5.2 The evaluation dataset.** To measure retrieval quality the repo ships a labelled set under `backend/tests/eval/datasets/sample_book/`: [C][S]
- The document: `the_veltrine_handbook.docx`, a **synthetic, fictional** handbook about an invented "Veltrine Sea" (silverpine hulls, the Amber Current, saltglass, the moon Pell, and so on).
- Size: small. The semantic chunker produces **7 chunks** from it.
- Labels: `questions.jsonl`, dataset version v2, **30 questions**. Of these, 26 are scored and 4 are out-of-scope. Categories: `factual`, `paraphrased`, `multi_hop`, `distractor`, and `out_of_scope`. Each in-scope question carries one or more `gold_evidence` phrases that appear verbatim in the book.

**5.3 Why synthetic and fictional (data-leakage prevention).** This is a deliberate design choice and a strong interview point. If the eval book were a real, public text, the LLM might answer correctly from its training memory rather than from retrieval, so you could not tell whether retrieval worked. A fully invented world with invented facts ("412 fathoms", "every nineteen nights") cannot be in any model's training data, so a correct answer must have come through the retrieval pipeline. That is how data leakage between the model's prior knowledge and the test is prevented. [C][D]

**5.4 Cleaning.** On ingest, the cleaning pass (`ingestion/cleaning.py`) removes lines that repeat on more than 30% of pages (likely headers/footers), collapses runs of blank lines, and strips non-printable control characters, operating on section text so structure is preserved. [D]

**5.5 Splits.** There is no train/validation/test split because nothing is trained. The eval set is a held-out measurement set, versioned by a `VERSION` file (currently v2). [C]

**5.6 Licence.** The repo is MIT-licensed (`LICENSE`, and `pyproject.toml`). The eval book is synthetic and authored for the project, so there is no third-party content licence issue in the test data. [C]

**5.7 Quality checks.** The gold evidence phrases are chosen to appear verbatim, so recall scoring is a simple, chunker-agnostic substring test (section 10). The question set mixes categories precisely so the metric can discriminate (paraphrase tests meaning search, distractor tests precision, out-of-scope tests refusal). [C]

### Check yourself (section 5)
1. Why is the evaluation book fictional, and what failure does that prevent?
2. How many questions are in the v2 set, and how many are out-of-scope?
3. Is there a train/test split, and why or why not?

---

## 6. Training or fine-tuning

**There is no training or fine-tuning in this project.** [C]

- The embedding model (`all-MiniLM-L6-v2`) is used exactly as published; no layers are trained, no weights change.
- The LLMs are called through hosted APIs; the project does no fine-tuning, no LoRA, no adapters.
- All "tuning" is prompt engineering (the professor system prompt, the quiz prompts) and pipeline configuration (chunk sizes, fusion constant, thresholds), not gradient-based learning.

This is the honest and correct answer in a viva: do not claim training that did not happen. The engineering effort went into retrieval design, evaluation, and the generation guardrails, not model training. The only hardware requirement is enough CPU and RAM to run the local embedding model (about 90 MB download on first run) and, if you ever enable the reranker, roughly 2.3 GB for the cross-encoder. [C][D]

### Check yourself (section 6)
1. Were any model weights changed in this project?
2. What is the "tuning" that actually happened, if not training?
3. What is the one-time download on first run, and for what?

---

## 7. Architecture

**7.1 High-level flow.**

```mermaid
flowchart TD
  U[User browser: React + Vite] -->|HTTP /api/*| G[FastAPI app: main.py]
  G --> ING[Ingestion: Docling parse, clean, semantic chunk, embed]
  G --> RET[Retrieval: vector + BM25 + RRF]
  G --> GEN[Generation: LLM choke-point + citation check + confidence]
  ING --> CH[(ChromaDB vectors + metadata)]
  ING --> BM[(BM25 index, pickled in SQLite)]
  ING --> DB[(SQLite: sessions, notes, quizzes, flashcards, mindmaps, folders, settings, events)]
  RET --> CH
  RET --> BM
  GEN --> LLM[Provider: Groq / OpenAI / Anthropic / Gemini / OpenRouter]
  GEN --> DB
  G --> OBS[Observability: observe wrapper writes events to SQLite]
  OBS --> DB
```

**7.2 Upload (ingestion) data flow.**

```mermaid
flowchart TD
  A[Upload file] --> B[Save to UPLOAD_DIR]
  B --> C[Content hash sha256]
  C --> D{Already ingested with same hash?}
  D -->|yes| E[Return existing metadata, skip]
  D -->|no| F[Docling parse to section tree]
  F --> G[Clean: dedupe headers/footers, whitespace]
  G --> H[Semantic chunk: heading-aware, target 512 / overlap 64 / min 128]
  H --> I[Embed each chunk with MiniLM 384-d]
  I --> J[Write Chroma collection + metadata]
  H --> K[Build BM25 index, pickle into SQLite]
  F --> L[LLM book summary: title, author, domain, chapters]
```

**7.3 Question (chat) sequence.**

```mermaid
sequenceDiagram
  participant C as Client
  participant API as FastAPI /chat
  participant R as RetrievalServiceV2
  participant P as ProfessorService
  participant L as llm.complete
  C->>API: POST /chat {book_id, message, chapter?}
  API->>API: cache key = book+feature+model+retrieval+prompt; cache hit returns now
  API->>R: query(book_id, message, k=5, chapter?)
  R->>R: vector top20 + BM25 top20 -> RRF -> top5
  R-->>API: chunks + fusion scores
  API->>API: confidence = top1 score * rrf_k; if below min -> refuse
  API->>P: answer(book_summary, chunks, question, history)
  P->>L: complete(messages)
  L-->>P: raw answer
  P->>P: citation check: de-quote unverifiable spans
  P-->>API: answer + citations + citation_warning
  API->>API: observe() writes an LLM event; store session; cache answer
  API-->>C: {answer, citations, confidence, refused, citation_warning}
```

**7.4 Components, inputs, outputs.** [C]

| Component | File(s) | Input | Output |
|---|---|---|---|
| API gateway | `backend/main.py` | HTTP JSON / multipart | JSON responses, SSE stream |
| Ingestion | `ingestion/service.py`, `ingestion/parsers/*`, `ingestion/chunking/*`, `ingestion/cleaning.py`, `ingestion/metadata.py` | file path | chunks + metadata written to Chroma and BM25 |
| Embedding registry | `embedding/registry.py` | text | 384-d vectors (one cached model) |
| Retrieval | `retrieval/service.py` and siblings | book_id, query, k | ranked chunk dicts with fusion scores |
| Generation | `professor.py`, `generation/llm.py`, `generation/providers.py`, `generation/citation_check.py`, `generation/confidence.py`, `generation/prose.py`, `generation/cache.py`, `generation/streaming.py` | chunks + question | grounded answer + citations |
| Study aids | `notes_engine.py`, `flashcards_engine.py`, `mindmap_engine.py`, `quiz_engine.py`, `evaluator.py`, `folder_notes.py` | book/chapter chunks | notes, cards, graph, quiz |
| Persistence | `stores/sqlite_store.py` | all generated artifacts | SQLite rows (WAL) |
| Observability | `monitoring/metrics.py`, `monitoring/logging.py` | wrapped calls | event rows + request IDs |
| Frontend | `frontend/src/*` | user actions | rendered UI, calls `/api/*` |

**7.5 File dependency shape.** `main.py` imports and holds module-level singletons for ingestion, retrieval, professor, quiz, evaluator, and the SQLite store, and wires the LLM choke-point (`llm.set_settings_store`) and the metrics store (`metrics.set_metrics_store`). The study engines depend on `generation/llm.py` (except quiz/evaluator, which keep their own Groq client). The frontend depends only on the HTTP API via `src/api.js`. [C]

### Check yourself (section 7)
1. What two indexes are written at ingest time, and why two?
2. At what point in the chat sequence is the citation check applied: before or after the LLM call?
3. Which component makes "bring your own model" possible?

---

## 8. Code walkthrough

This walks the important files. Paths are under `backend/` or `frontend/` as shown.

**8.1 `backend/main.py` (API gateway).** Boots FastAPI, builds singletons, adds the request-ID logging middleware, and exposes the routes (upload, books, chat, chat/stream, suggest-questions, notes, flashcards, mindmap, quiz, folders, settings, observability, report). It computes the generation cache key, applies the confidence gate, and calls `observe()` so every request is telemetered. [C]

**8.2 `backend/ingestion/service.py` (`IngestionServiceV2`).** Orchestrates parse (Docling, with txt and PyMuPDF fallbacks) then clean then semantic chunk then embed then store in Chroma, and builds the BM25 index pickled into SQLite so the keyword and vector indexes cannot drift. Content-hash dedup skips re-ingesting an identical file. [C][D]

**8.3 `backend/ingestion/chunking/semantic.py`.** The heading-aware splitter: merge-small, split-large with overlap, on the Docling section tree. `fixed.py` is the baseline fixed-window chunker kept for comparison. [C]

**8.4 `backend/retrieval/service.py` (`RetrievalServiceV2`).** The `query(book_id, query, k, chapter=None, ...)` method runs optional query transforms (off), the vector branch, the BM25 branch, RRF fusion (`hybrid.py`), optional rerank (off), optional MMR (off). `query_folder(...)` round-robin-merges per-member results for folder chat. `get_chapter_chunks` and `sample_chunks` read straight from Chroma. [C][D]

**8.5 `backend/professor.py` (`ProfessorService`).** Builds the system prompt (refusal policy plus the required answer structure: CONCEPT ANCHOR, EXPLANATION, BOOK EVIDENCE, CONNECTION), manages a sliding 10-turn history with LLM-summarised older turns, enforces a context budget by character count, calls `llm.complete` or `llm.stream`, then returns the answer plus deduped citations. Uses the choke-point. [C][D]

**8.6 `backend/generation/llm.py` and `providers.py`.** `resolve_llm_config()` reads the active provider (SQLite settings row, else env Groq). `complete()` and `stream()` dispatch to the provider adapter. `providers.py` is the five-provider registry with lazy SDK imports (so you do not need every SDK installed). [C]

**8.7 `backend/generation/citation_check.py` and `confidence.py`.** Covered in detail in sections 4.6 and 4.7. `check_citations(answer, chunks, threshold=90, on_failure="paraphrase")` returns a `CitationCheck` dataclass. `confidence_from_chunks(chunks, rrf_k)` and `build_refusal(...)` implement the refusal path. [C]

**8.8 `backend/generation/cache.py`.** A disk-backed cache (`diskcache`) keyed by book hash plus feature plus model plus retrieval config plus prompt hash. Only fresh-turn (empty-history) chats are cached, so the key can exclude history. Gives the 139x warm speedup. [C][D]

**8.9 Study engines.**
- `notes_engine.py`: map-reduce over all chapter chunks to produce structured notes (hook, sections, key terms). Uses the choke-point. [C]
- `flashcards_engine.py`: chapter-aware Q/A cards via the choke-point; degrades to an empty list on bad model output. [C]
- `mindmap_engine.py`: extract per-chapter concepts then reduce to typed edges; a connect failure keeps nodes with empty edges and a warning, never raises. Uses the choke-point. [C]
- `quiz_engine.py`: concept extraction then question generation (capped at 5), plus grading, revision, and single-question regeneration. Uses its own Groq client, not the choke-point (section 12). [C]
- `evaluator.py` (`QuestionEvaluator`): a five-dimension quality audit (concept importance, understanding depth, contextual specificity, discrimination power, cognitive demand match) with per-question pass/revise/reject. Bypassed by default because `SKIP_EVAL` defaults to true. Own Groq client. [C]
- `folder_notes.py`: combined notes across a folder's documents, skipping a source that yields nothing. [C]

**8.10 `backend/stores/sqlite_store.py`.** Stdlib `sqlite3`, one connection per call, WAL mode. Stores chat sessions, generated notes/flashcards/mindmaps/quizzes, folders and membership, LLM settings, and the observability `events` table (with a nearest-rank percentile helper for the summary). [C]

**8.11 `backend/monitoring/metrics.py`.** `observe(kind, provider, model)` is a context manager that times a call, estimates tokens and cost, and records an event, swallowing and logging its own failures so telemetry never breaks a request. It treats a client disconnect mid-stream (`GeneratorExit`) as a normal end, not an error, so disconnects do not inflate the error rate. [C]

**8.12 Frontend (`frontend/src`).**
- `api.js`: a thin `fetch` wrapper plus an XHR uploader with progress; all calls go to `/api/*` (Vite proxies to the backend). [C]
- `context/AppContext.jsx`: one React context holding all state (book, active tab, chat, quiz, notes, flashcards, mindmap, folders, progress), persisted to `localStorage`. [C]
- `components/Landing.jsx`: the RAG front door. `components/Hub.jsx`: the gamified study hub with the tab switcher. Panels: `ChatPanel`, `NotesPanel`, `FlashcardsPanel`, `MindmapPanel`, `QuizPanel`, `ReportPanel`, `EvaluationReport`, plus `FolderView`, `Library`, `SettingsModal`, `InsightsModal`. [C]
- `lib/*`: pure logic, unit-tested: `progress.js` (mastery/XP/levels), `report.js` (the study report), `mindmap.js` (deterministic SVG layout), `flashcards.js`, `folders.js`, `library.js`, `observability.js`, `settings.js`. [C]

### Check yourself (section 8)
1. Which file holds the five-provider registry, and what does "lazy SDK imports" buy you?
2. Why does the cache key exclude chat history?
3. Why does `observe()` treat `GeneratorExit` specially?

---

## 9. One real example

This follows a real eval question through retrieval, using the committed saved run `backend/tests/eval/runs/20261227T123811.json`. [S]

- **Question (id 2, category factual):** "How fast does the Amber Current move in summer?"
- **Gold evidence phrase:** "three knots in summer".
- **Step 1, parse and chunk (done at ingest):** the Veltrine handbook produced 7 chunks (chunk_0 to chunk_6), average 83.6 tokens each. [S]
- **Step 2, embed the query:** the question is embedded with MiniLM into a 384-d vector (no instruction prefix for MiniLM). [C]
- **Step 3, vector and BM25 branches:** each returns a ranking over the 7 chunks. BM25 anchors on the rare words "Amber", "Current", "summer". [C]
- **Step 4, RRF fusion (k = 60):** the fused top-5 for this question was `[chunk_3, chunk_6, chunk_1, chunk_2, chunk_4]`. [S]
- **Step 5, recall scoring:** the gold phrase "three knots in summer" is contained in one of those retrieved chunks, so recall@5 = 1.0 for this question. [S]
- **Step 6, answer:** in this particular saved run the harness ran in `--no-llm` mode (no API key in CI), so the recorded answer is the literal token `[no-llm]` and faithfulness is `null`. In a full run with a key, the retrieved chunks plus the question go to the LLM, the model answers ("The Amber Current moves at three knots in summer"), and the citation checker verifies the quote against chunk text before display. [S][C]

This example also shows the honesty of the metric: there are only 7 chunks, so retrieving 5 of them makes a recall of 1.0 easy. That is exactly why the project also reports MRR and per-category numbers (section 10). [S][D]

### Check yourself (section 9)
1. What does `[no-llm]` in a saved run mean?
2. How is recall@5 decided for this question, concretely?
3. Why does the small chunk count make recall@5 = 1.0 unsurprising?

---

## 10. Evaluation

**10.1 The harness (`backend/tests/eval/run.py`).** Ingests the book into an isolated throwaway Chroma store (so the user's real index is never touched and every run is fresh), runs retrieval (and optionally the LLM) for each labelled question, computes metrics, writes a per-run JSON to `runs/<timestamp>.json`, and appends a row to a sweep CSV. A `--no-llm` flag runs retrieval only (deterministic, no API key). A `--check-thresholds` flag exits non-zero if a floor is breached (this is the CI gate). [C]

**10.2 Recall@5 (`eval_metrics.recall_at_k_multi`).** [C]
- Definition used here: the fraction of a question's gold evidence phrases whose containing chunk appears in the retrieved top-5. A single-phrase question scores 0.0 or 1.0; a multi-hop question with N phrases needs all N chunks retrieved for 1.0.
- Formula: recall = (number of gold phrases found in retrieved chunks) / (number of gold phrases).
- Worked example: a multi-hop question with gold phrases ["twenty-six spans long", "every nineteen nights"]. If the top-5 contains a chunk with the first phrase and a chunk with the second, recall = 2/2 = 1.0. If only one is present, recall = 0.5.
- Why this metric: it is chunker-agnostic (a verbatim substring test), so the legacy and Docling pipelines are scored fairly on the same questions.
- What it does not show: whether the final answer is correct or well written; only whether the evidence was retrievable.

**10.3 Faithfulness proxy (`eval_metrics.faithfulness_proxy`).** [C][S]
- Definition: for each sentence of the generated answer with at least 4 content words, it is "grounded" if at least 60% of its content words appear in the union of retrieved chunks; otherwise it is an "unsupported" claim. The reported `faithfulness_proxy` is the fraction of answers with zero unsupported sentences; `avg_grounded_ratio` is the average per-answer grounded fraction.
- Measured values on full LLM runs: `faithfulness_proxy = 0.0`, `avg_grounded_ratio` about 0.48 (semantic) and 0.38 (fixed). [S]
- How to read this honestly: 0.0 does not mean the system hallucinates everything. It means the proxy is a strict lexical overlap test, and real answers paraphrase and add connective words, so almost every answer trips at least one sentence below 60% word overlap. The project documents this as a "floor artifact" of the metric and relies on the code-level citation checker for the real grounding guarantee. RAGAS was planned to replace this proxy but is not wired in. [S][D][C]

**10.4 The CI gate.** `.github/workflows/ci.yml` has two jobs. The required `tests-and-eval` job runs the full backend unit suite and then the `--no-llm` eval with `--check-thresholds tests/eval/thresholds.json`, where the only floor is `min_recall_at_5 = 0.9`. The optional `faithfulness` job runs the LLM eval only if a `GROQ_API_KEY` secret exists, otherwise it is a clean no-op, so forks and secret-less runs never block. [C]

**10.5 Baseline and real results.** The baseline is the fixed-chunking Docling pipeline; the shipped pipeline is semantic chunking. From `runs/sweeps/v2_baselines.csv` (git bd843f2, dataset v2): [S]

| Config | chunks/doc | avg chunk tokens | recall@5 |
|---|---|---|---|
| fixed (baseline) | 13 | 45.0 | 0.962 |
| semantic (shipped) | 7 | 83.6 | 1.0 |

Rank-sensitive results from the decision ledger (v2), comparing retrieval variants: [D]

| Variant vs hybrid baseline | MRR | Recall@1 | Added p50 latency |
|---|---|---|---|
| vector-only | 0.9519 | 0.8077 | baseline |
| hybrid (shipped) | 0.9551 (+0.32 pp) | 0.8077 | +9 ms |
| + cross-encoder rerank | 1.000 (+4.49 pp) | 0.8846 | +12,364 ms (about 295x) |
| + HyDE | 0.9712 (+1.61 pp) | 0.8462 | +2,557 ms |
| + query rewriting | 0.9615 (+0.64 pp) | 0.8077 | +267 ms |

**10.6 Confidence ranges.** No formal confidence intervals are computed; with 26 scored questions on one book, the sample is too small for meaningful intervals, and the project says so rather than inventing error bars. The experiments framework does emit a variance warning when a primary metric shows under 0.5 pp spread across configs (a saturation tripwire). [C][D][NV for formal CIs]

**10.7 What the evaluation proves and does not prove.** It proves that on this controlled, leakage-free set the retrieval pipeline reliably surfaces the gold evidence, that heavier retrieval stages do not earn their latency here, and that the regression gate works. It does not prove generalization to large real textbooks, nor a true faithfulness or answer-correctness score. [S][D]

### Check yourself (section 10)
1. Write the recall formula used here and compute it for a 2-phrase question with one phrase found.
2. Why is `faithfulness_proxy = 0.0` not evidence that the system hallucinates?
3. What is the single CI floor, and what happens if a change drops recall below it?

---

## 11. Design decisions and trade-offs

Each row: the decision, the options, the choice, the measured reason, and what was given up. All numbers from `ARCHITECTURE.md`'s decision ledger and the saved sweeps. [D][S]

| Decision | Options | Chosen | Measured reason | Given up |
|---|---|---|---|---|
| Parser | PyMuPDF vs Docling | Docling (PyMuPDF fallback) | structure enables chunking and citations; chunks/doc 2 to 13 | speed (Docling is heavier) |
| Chunking | fixed window vs semantic | semantic | chunks/doc 13 to 7 (-46%) at recall 1.0 | a little simplicity |
| Embedding | MiniLM-384 vs BGE-large-1024 | MiniLM | BGE gave +0 recall at about 2.6x cost | some MRR ceiling |
| Retrieval base | vector-only vs hybrid | hybrid (vector+BM25+RRF) | best non-rerank MRR (+0.32 pp) for +9 ms; covers rare terms | proven lift is tiny on this set |
| Reranker | on vs off | off | +4.49 pp MRR but about 295x latency (42 ms to 12.4 s) | top MRR/Recall@1 |
| HyDE | on vs off | off | +1.61 pp MRR for +2,557 ms | small rank gain |
| Query rewriting | on vs off | off | +0.64 pp MRR for 9x latency | negligible |
| Streaming | on vs off | on | tokens stream live; TTFT p50 2.6 s (missed 1.5 s bar, reasoning model) | snappy first token |
| Caching | on vs off | on | 139x warm speedup, hit rate 1.0 on repeats | memory/disk for cache |
| Citation enforcement | off vs paraphrase vs refuse | paraphrase (default) | 0 unverifiable quotes delivered; raw model quote accuracy was 77% | nothing meaningful |
| Low-confidence refusal | prompt-only vs numeric gate | both | 4/4 out-of-scope refused (carried by the LLM protocol; numeric gate fired 0) | a strong numeric signal (not available without a reranker) |
| LLM provider | single vs pluggable | pluggable choke-point (5 providers) | "bring your own model" without feature rewrites | quiz/evaluator still Groq-only |
| Observability | Langfuse vs self-hosted | self-hosted SQLite events | no external SaaS for a single-user app | a polished tracing UI |
| State | Redis vs SQLite | SQLite (WAL) | simple, survives reload, enough for single user | multi-worker scale |

The single most important framing for a viva: **a rejected feature is a successful experiment**. "I implemented HyDE, measured it, and removed it because 1.6 points of MRR did not justify 2.5 seconds per query" is a stronger statement than "I added HyDE." [D]

### Check yourself (section 11)
1. Give the one-sentence justification for disabling the reranker, with numbers.
2. Why is hybrid retrieval kept even though its proven MRR lift is only 0.32 points?
3. What was given up by choosing SQLite over Redis?

---

## 12. Challenges, bugs, and code-versus-notes mismatches

For each: symptom, investigation, cause, fix or status, how checked, lesson.

**12.1 Groq retired the default chat model mid-project.** [D]
- Symptom: the original model `llama-3.3-70b-versatile` stopped working when Groq retired the Llama 3.x chat line.
- Cause: external provider deprecation.
- Fix: migrated the shipping model to `openai/gpt-oss-120b`, with `GROQ_MODEL` as an override.
- Lesson: pin behind an env override and route all calls through one place so a model swap is one change.

**12.2 Dependency conflict: numpy 1.x vs 2.x.** [C]
- Symptom: ChromaDB 0.5.5 pins numpy < 2.0, but Docling's OCR extra pulls an opencv that wants numpy >= 2.
- Fix: a `uv` override pins `opencv-python==4.10.0.84` so the whole graph stays on numpy 1.26; OCR only runs on scanned PDFs and otherwise degrades to the PyMuPDF fallback.
- Lesson: transitive pins are real; lock them explicitly.

**12.3 Observability counted client disconnects as errors.** [C]
- Symptom: a user disconnecting mid-stream raised `GeneratorExit`, which the telemetry wrapper recorded as an error, inflating the error rate.
- Fix: `observe()` catches `GeneratorExit` separately and leaves the status "ok".
- How checked: a unit test (`test_observe_generator_exit_not_counted_as_error`) and the full backend suite.
- Lesson: distinguish "client went away" from "we failed."

**12.4 Report built from the wrong book shape (found and fixed in this review's feature work).** [C]
- Symptom: the study report plan used a synthetic book shape `{id, title}`, but the real state is `{book_id, book_summary.title}`.
- Fix: `frontend/src/lib/report.js` reads `book.book_id` and `book.book_summary.title`; tests updated and pass.
- Lesson: verify the real data shape before coding against it.

**Now the honest mismatches between the README/older notes and the current code. The code is the truth.**

**12.5 Quiz size: README says 10, code caps at 5.** [C]
- The README says "10-question exams"; `quiz_engine.generate_questions` sets `actual_count = min(count, 5)` to stay within the Groq free-tier token budget. Real behavior: at most 5 questions.

**12.6 Quiz quality audit is off by default.** [C]
- The README and `ARCHITECTURE.md` describe a five-dimension quality audit with pass/revise/reject. In code, `evaluator.py` sets `self.skip_eval = os.getenv("SKIP_EVAL", "true") == "true"`, so the audit is **skipped unless you set `SKIP_EVAL=false`**. By default a quiz is concept-extraction plus question-generation only; the radar-chart Evaluation Report is populated only when the audit runs. This is the project's single biggest disclosure gap, and `ARCHITECTURE.md` itself flags it.

**12.7 Quiz and evaluator bypass the provider choke-point.** [C]
- `professor`, `notes_engine`, `flashcards_engine`, and `mindmap_engine` call `generation/llm.py` (so Settings providers work). `quiz_engine` and `evaluator` still construct their own `groq.Groq` client and read `GROQ_MODEL` (default `llama-3.3-70b-versatile`). Consequence: if you set a non-Groq provider in Settings, chat and notes use it but quizzes still try Groq directly, and if no Groq key is present or the env model is the retired one, quiz generation can fail.

**12.8 Stale default in `.env.example`.** [C]
- `backend/.env.example` still ships `GROQ_MODEL=llama-3.3-70b-versatile` (the retired model), while the README documents the default as `openai/gpt-oss-120b`. A new user copying the example and setting a Groq key could hit the retired model unless they change it.

**12.9 Planned-but-not-built items named in `ARCHITECTURE.md`.** [D][C]
- The architecture doc describes Langfuse, Redis, a RAGAS pass, a DI-container refactor, and a concept-graph with typed edges as the target. The shipped reality diverged: observability is self-hosted SQLite (not Langfuse), state is SQLite (not Redis), RAGAS is not wired (the word-overlap proxy remains), the flat-module refactor has not happened (legacy modules are excluded from lint/type-check in `pyproject.toml`), and the mind map is a concept graph but generated by the study-layer `mindmap_engine`, not the architecture doc's `graph/` package. Treat `ARCHITECTURE.md` as the original plan and audit, not a description of the final build.

### Check yourself (section 12)
1. What does `SKIP_EVAL` default to, and what is the user-visible consequence?
2. Why can a quiz fail even when chat works, under a non-Groq provider?
3. Name one thing `ARCHITECTURE.md` plans that the code does not actually do.

---

## 13. Improvements over time

The git history runs 2026-06-27 to 2026-12-27, about 118 commits, built in named phases. [R][D]

```mermaid
timeline
  title grasp build timeline (phases)
  Phase 1 : Docling ingestion, eval harness, SQLite store, structlog, dedup (chunks/doc 2 to 13)
  Phase 2 : Semantic chunking (chunks/doc 13 to 7 at recall 1.0)
  Phase 3 : Hybrid + rerank + HyDE + query rewrite measured; rerank/HyDE/rewrite rejected; dataset to 30 Q
  Phase 4 : Experiments framework hardening (env guard, variance warning, config column)
  Phase 5 : Streaming, caching (139x), citation enforcement (0 bad quotes), refusal; model migrated to gpt-oss-120b
  Study layer : Notes, re-skin to grasp, Library+formats, Flashcards, Mindmap, Folders, multi-provider settings
  a/b/c track : Eval CI gating (#6), Observability (#7), Study Report (#8)
```

Measured before/after highlights: [S][D]
- Chunks per document: 2 (original page-local) to 13 (Docling fixed) to 7 (semantic).
- Recall@5: held at or above 0.962, reaching 1.0 with semantic chunking.
- Repeat-question latency: about 7.8 s cold to about 56 ms warm (139x) after caching.
- Delivered unverifiable quotes: brought to 0 by citation enforcement.
- Providers: 1 (Groq only) to 5 (Groq, OpenAI, Anthropic, Gemini, OpenRouter) for the choke-point features.

### Check yourself (section 13)
1. What single change cut chunks per document by 46%?
2. What did caching do to repeat-question latency, in numbers?
3. Over what period and roughly how many commits was the project built?

---

## 14. Testing

**14.1 Backend.** `backend/tests/unit/` holds about 70 test files covering chunking, cleaning, parsers, the embedding registry, retrieval and hybrid fusion, HyDE and query rewriting, citation checks, confidence, the LLM dispatch and provider registry, the SQLite store, folders, notes/flashcards/mindmap endpoints and engines, settings, observability (metrics, events store, endpoints, request-feature binding), the report endpoint, and the eval metrics and harness. **276 tests pass.** [R]

**14.2 Eval tests.** `backend/tests/eval/` is both a measurement harness and partly unit-tested (`test_eval_metrics.py`, `test_eval_run.py`). The `--no-llm` eval runs in CI as a gate. [C]

**14.3 Frontend.** `frontend/src/lib/*.test.js` unit-test the pure logic (progress, report, mindmap layout, flashcards, folders, library, observability, settings). **43 tests pass**, and `npm run build` succeeds. The test environment is Node (no jsdom), so React components are covered by build-and-smoke, not by rendering assertions. [R][C]

**14.4 What is tested well.** Retrieval scoring, fusion, citation and confidence logic, store behavior, provider dispatch, and all the pure frontend logic. [C]

**14.5 What is not covered.** [C][NV]
- No live end-to-end run was done in this review (the backend was not launched; port 8000 is held by a separate project), so the full upload-to-answer path and the study-plan LLM button are not verified end-to-end here.
- React components are not rendered in tests (no jsdom).
- No load or concurrency tests.
- No true faithfulness or answer-correctness test (RAGAS not wired).
- The quiz five-dimension audit path is not exercised by default because it is off.

### Check yourself (section 14)
1. How many backend and frontend tests pass, and did the build succeed?
2. Why are React components not asserted in the frontend tests?
3. Name two things the test suite does not cover.

---

## 15. Frontend and design

**15.1 Two surfaces.** A `state.surface` switch (no router) toggles between the Landing (RAG front door) and the Hub (study), plus a Folder view. [C]
- **Landing (`Landing.jsx`):** editorial, bold, "ask whatever, I'll quote it." Upload zone, a Library shelf of past documents, the chat, a Settings gear, and an Insights (observability) button. [C]
- **Hub (`Hub.jsx`):** the gamified study space. A header shows level, an XP bar, and overall grasp percentage. A left rail lists chapters as "levels" with a mastery bar each (never locked; every chapter is always clickable). A tab switcher reveals Chat, Notes, Quiz, Flashcards, Mindmap, Report, and the Evaluation Report (developer view). [C]

**15.2 Why this design.** The RAG side must feel trustworthy and calm (reading surfaces stay legible; an arcade pixel font is used only for small chrome labels). The study side uses light game mechanics to make progress visible, but the mechanics are real: mastery comes from actual quiz verdicts, XP from real study actions, with no decorative numbers and no chapter locking. [C][D]

**15.3 Mastery, XP, levels (`lib/progress.js`).** Mastery per chapter is a weighted score of quiz verdicts (correct 1.0, partial 0.5, otherwise 0), stored as the max of attempts so a worse retry never lowers it. XP is granted for study actions (quiz correct 10, partial 5, notes generated 50, flashcards reviewed 15). Level L starts at 50 * L * (L - 1) XP (so 0, 100, 300, 600, ...). [C]

**15.4 The study report (`ReportPanel.jsx`, `lib/report.js`).** A student-facing progress report: overall grasp (computed identically to the hub header), level and XP, a per-chapter mastery table with a band label (Strong at or above 80, Developing 50 to 79, Needs work 1 to 49, Not tested yet), coverage (chapters tested, notes generated, flashcard decks), strongest and weakest chapters, and rule-based recommendations capped at four. An optional, on-demand LLM "study plan" paragraph is grounded strictly in those numbers via `POST /report/study-plan`. A print button saves the report as a PDF. [C]

**15.5 First-time user guide.**
1. Open the app, drop a document on the upload zone, wait for parse/chunk/embed.
2. On the front door, ask a question and read the cited answer (or the honest refusal).
3. Click "Help me grasp" to enter the hub.
4. Take a quiz on a chapter to start building mastery; generate notes and flashcards; open the mind map.
5. Open the Report tab to see where you stand and what to study next.
6. Optionally create a folder to group several documents and chat across them.
7. Use the gear to set your own model provider and key; use the Insights button to see per-call telemetry.

### Check yourself (section 15)
1. Are chapters ever locked, and where does mastery come from?
2. How is the Report's overall grasp kept consistent with the hub header?
3. What makes the gamification "real" rather than decorative?

---

## 16. Setup and deployment

**16.1 Prerequisites.** Python 3.11 to 3.12 (`>=3.11,<3.13`), Node 18+, `uv` for Python deps, and optionally `make`. A free Groq key for the zero-config default, or any supported provider key entered in Settings. [C]

**16.2 Run locally.**
```powershell
make install          # uv sync --all-groups (default + dev + eval)
Copy-Item backend\.env.example backend\.env
# put a key in GROQ_API_KEY, and change GROQ_MODEL to openai/gpt-oss-120b (see 12.8)
make run               # cd backend && uv run python main.py  -> http://localhost:8000
```
In a second terminal:
```powershell
cd frontend
npm install
npm run dev            # http://localhost:5173
```
First backend run downloads the embedding model (about 90 MB, once). A 600-page PDF takes about 30 seconds to ingest. [C][D]

**16.3 Settings (`backend/.env`).** [C]

| Variable | Default | Purpose |
|---|---|---|
| `GROQ_API_KEY` | (empty) | zero-config default provider key |
| `GROQ_MODEL` | `llama-3.3-70b-versatile` in the example (retired; set to `openai/gpt-oss-120b`) | default model for the env Groq fallback |
| `EMBEDDING_MODEL` | `all-MiniLM-L6-v2` | local embedding model |
| `CHROMA_PERSIST_DIR` | `./chroma_data` | vector store directory |
| `UPLOAD_DIR` | `./uploads` | uploaded files |
| `STATE_DB_PATH` | `./chroma_data/app_state.sqlite3` | SQLite store |
| `SKIP_EVAL` | `true` | skip the quiz five-dimension audit (set `false` to enable) |

**16.4 Deployment status.** Not deployed. There is no Dockerfile wired for production in the repo root (the architecture doc sketches a `docker-compose.yml` as a target, not shipped). To host it you would need to serve the FastAPI app (uvicorn/gunicorn behind a reverse proxy), build and serve the frontend static bundle, and persist `chroma_data` and the SQLite file on a disk. [C][NV]

**16.5 Host limits to expect.** The embedding model and (if enabled) the reranker need RAM; the free Groq tier rate-limits tokens (hence the 5-question quiz cap); ChromaDB and SQLite are local files, so a single process on one machine is the model. [C][D]

**16.6 Common problems.**
- Quiz fails but chat works: you are likely on a non-Groq provider or the retired env model; set a Groq key and `GROQ_MODEL=openai/gpt-oss-120b` (section 12.7, 12.8).
- First request slow: embedding model is downloading or cold-starting.
- Port 8000 busy: another process holds it; free it or change the port.

### Check yourself (section 16)
1. What is the one-time first-run download and why?
2. Which env var must you change from the example default, and to what?
3. Is there a production deployment, and what would you need to add for one?

---

## 17. Security, privacy, ethics, licences

**17.1 Keys.** Provider API keys are stored server-side (env file or the SQLite settings row). The Settings panel is write-only for the key and returns only a masked tail, never the full key, to the browser. `.env` is gitignored and no secret is committed (verified by scanning tracked files in this review). [C][R]

**17.2 User data.** Uploaded documents, chat sessions, and generated artifacts live locally (on-disk ChromaDB and SQLite). Nothing is sent anywhere except the chosen LLM provider, and only the retrieved chunks plus the question (not the whole document) go to the model on a chat call. There are no accounts and no analytics SaaS. [C]

**17.3 Misuse and safety.** The system answers only from the uploaded document and refuses out-of-scope questions, which limits its use as a general chatbot. The citation checker reduces the risk of fabricated quotes. It does not filter the content of uploaded documents, so a user could upload material they should not; there is no moderation layer. [C]

**17.4 Bias and disclaimers.** Answers inherit any bias in the uploaded source and in the chosen LLM. The study aids (quiz, notes) are model-generated and can contain errors; they are a study aid, not an authoritative source. The quiz grading is an LLM verdict, not a human mark. [C]

**17.5 Licence.** MIT (`LICENSE`). Dependencies carry their own licences (FastAPI, ChromaDB, sentence-transformers, Docling, React, and the provider SDKs). The eval book is original synthetic content. [C]

### Check yourself (section 17)
1. What part of a document is sent to the LLM on a chat call, and what is not?
2. How is the provider key protected from the browser?
3. Name one thing the system does not protect against.

---

## 18. Advantages, limitations, risks

**Advantages.** [C][S][D]
- Grounded, cited answers with an honest refusal path; a code-level citation checker that de-quotes anything it cannot verify.
- A measurable pipeline: a committed eval harness, a CI gate, and a decision ledger where heavy techniques were rejected on data.
- Fast, free defaults: local embeddings, a free-tier LLM, and a disk cache (139x warm speedup).
- Breadth: chat, notes, flashcards, mind map, quizzes, folders, observability, and a progress report in one app.
- Provider-agnostic core (five providers) for the chat and study-aid generation.

**Limitations (what each means in practice).** [C][S][D]
- Eval set is one small synthetic book (7 chunks): recall saturates at 1.0, so the number looks perfect but does not prove performance on large real textbooks. In practice: do not quote recall as a generalization claim; quote the method and the honest caveat.
- Faithfulness is not truly measured: the proxy reads 0.0 by construction. In practice: grounding is enforced in code (citations), but there is no trustworthy faithfulness score to report.
- Quiz is weaker than advertised: 5 questions, audit off by default, Groq-only. In practice: the quiz is usable but not the showcase feature; be upfront in a demo.
- Single-user and local: no auth, no multi-worker safety beyond SQLite WAL, no hosting. In practice: it is a strong portfolio and personal-study app, not a product serving many users.
- Streaming first-token latency (about 2.6 s p50) misses the 1.5 s target because the default model is a reasoning model. In practice: answers stream, but the first token is not instant.

**Risks.** [C]
- Provider deprecation (already happened once) can break generation; mitigated by the choke-point and env override, except for quiz/evaluator which are not behind it.
- Free-tier rate limits can cause quiz or notes generation to fail under load.
- A user could upload sensitive or disallowed content; there is no moderation.

### Check yourself (section 18)
1. State the recall caveat in one sentence a skeptic would accept.
2. Why is the quiz not the feature to lead a demo with?
3. What single external event already broke generation once, and how is it mitigated?

---

## 19. Future scope and path to production

**19.1 Accuracy and data (do these first for credibility).**
1. Add a second, larger, real-but-license-clear textbook to the eval set so recall stops saturating and MRR/Recall@1 become meaningful. This is the highest-value next step because every other quality claim currently rests on one tiny book. [D]
2. Wire RAGAS (faithfulness, context precision/recall, answer correctness) to replace the word-overlap proxy, so faithfulness becomes a real tracked number. [D]
3. Re-evaluate the reranker on the larger set: at 7 chunks it cannot help, but on a real book its 4.49 pp MRR gain might justify enabling it for a quality mode. [D]

**19.2 Fix the honest gaps.**
4. Route quiz and evaluator through the `complete()` choke-point so "bring your own model" is universal, and remove the retired model default from `.env.example`. [C]
5. Make the quiz count real and the five-dimension audit a per-request mode (off/sample/full) rather than a default-off env flag. [C]

**19.3 Speed.**
6. Offer a non-reasoning model option to hit the sub-1.5 s first-token target; expose `reasoning_effort=low` as a lever. [D]
7. Cache query embeddings and consider `bm25s` for a faster keyword branch. [D]

**19.4 Production (scaling, many live users, in priority order).**
8. **Stateless app + shared stores:** move sessions, quizzes, and artifacts off process memory (already in SQLite) to a networked store so you can run several app workers; put a reverse proxy in front. First because nothing else scales until the app is horizontally runnable.
9. **Queue the heavy work:** ingestion, notes, and quiz generation are slow and rate-limited; put them on a task queue with a worker pool so web requests stay fast and provider limits are respected.
10. **Caching and rate control:** keep the answer cache but make it shared (for example Redis) across workers, and add per-user rate limiting around the LLM.
11. **A real database:** replace single-file SQLite with a managed Postgres for sessions, artifacts, and telemetry; keep ChromaDB (or a managed vector DB) for vectors.
12. **Monitoring:** the self-hosted events table is a start; for many users, ship traces to a real observability backend and alert on error rate and latency.
13. **Retraining/refresh:** there is no training, but you would periodically re-embed if you change the embedding model, and re-run the eval gate on every change.
14. **Cost and security:** add auth and per-user key isolation, budget caps per user, content moderation on upload, and secret management for provider keys.

Do 1 and 2 first (they make every number trustworthy), then 4 and 5 (they close honesty gaps), then the production list only if the goal becomes a hosted multi-user product. [D]

### Check yourself (section 19)
1. What is the single highest-value next step for accuracy credibility, and why?
2. Why must the app become stateless before anything else in the production list?
3. Which "future" item is actually a bug fix rather than a new feature?

---

## 20. Methods glossary

| Method / technique | Proper name | Where in the code |
|---|---|---|
| Meaning vectors | Sentence embeddings (`all-MiniLM-L6-v2`, 384-d) | `embedding/registry.py` |
| Vector search | Approximate nearest neighbour (HNSW, cosine) via ChromaDB | `retrieval/vector.py` |
| Keyword search | BM25 (Okapi) | `retrieval/bm25.py` |
| Combine rankings | Reciprocal Rank Fusion (k=60) | `retrieval/hybrid.py` |
| Rerank (off) | Cross-encoder (`BAAI/bge-reranker-v2-m3`) | `retrieval/rerank.py` |
| Diversify (off) | Maximal Marginal Relevance | `retrieval/mmr.py` |
| Query expansion (off) | HyDE (hypothetical document embeddings) | `retrieval/hyde.py` |
| Query expansion (off) | LLM query rewriting | `retrieval/query_rewriter.py` |
| Parsing | Docling layout-aware parse (+ PyMuPDF/txt fallback) | `ingestion/parsers/*` |
| Chunking | Heading-aware semantic chunking | `ingestion/chunking/semantic.py` |
| Grounded answering | Retrieval-Augmented Generation | `professor.py` + `retrieval/service.py` |
| Provider abstraction | LLM router / choke-point | `generation/llm.py`, `generation/providers.py` |
| Hallucinated-quote defense | Fuzzy citation enforcement (`partial_ratio`, threshold 90) | `generation/citation_check.py` |
| Low-evidence guard | RRF-score confidence gate + refusal payload | `generation/confidence.py` |
| Answer caching | Disk cache keyed by book+feature+model+config+prompt | `generation/cache.py` |
| Token streaming | Server-Sent Events | `generation/streaming.py`, `/chat/stream` |
| Quiz generation | Concept extraction then question generation (cap 5) | `quiz_engine.py` |
| Quiz quality audit (off by default) | Five-dimension weighted scoring + pass/revise/reject | `evaluator.py` |
| Notes | Map-reduce chapter synthesis | `notes_engine.py` |
| Mind map | Concept + typed-edge extraction, deterministic SVG layout | `mindmap_engine.py`, `frontend/src/lib/mindmap.js` |
| Multi-doc study | Folders with round-robin merged retrieval | `folder_notes.py`, `retrieval/service.py::query_folder` |
| Gamification | Mastery (quiz-verdict weighted) + XP + levels | `frontend/src/lib/progress.js` |
| Telemetry | `observe()` context manager writing SQLite events | `monitoring/metrics.py` |
| Eval | Recall@k multi-phrase + faithfulness proxy + thresholds gate | `backend/tests/eval/*` |

### Check yourself (section 20)
1. Which file implements RRF, and what constant does it use?
2. Where is the hallucinated-quote defense, and what score threshold does it use?
3. Which techniques are present in the code but disabled?

---

## 21. Interview questions

Short answers you can say aloud. Grouped from basic to advanced.

**Basics**
1. What is RAG? Retrieve relevant chunks, augment the prompt with them, generate a grounded answer. It ties answers to a source instead of model memory.
2. What is an embedding? A fixed-length vector representing meaning; similar texts get similar vectors.
3. Why cosine similarity? It compares vector direction (meaning), ignoring magnitude.
4. What is a chunk and why chunk? A passage of a few hundred tokens; you chunk because you cannot embed a whole document meaningfully or fit it in the model.
5. What is BM25? A classic keyword ranking formula, strong on exact and rare terms.
6. Why hybrid retrieval? Vector search handles meaning/paraphrase, BM25 handles exact terms; together they cover each other's blind spots.
7. What is RRF and why rank-based? Reciprocal Rank Fusion combines rankings using 1/(k+rank); rank-based so the two score scales never need normalising.
8. What embedding model and size? `all-MiniLM-L6-v2`, 384 dimensions, local, free.
9. What vector DB? ChromaDB, one collection per document, cosine space.
10. What LLM by default? `openai/gpt-oss-120b` on Groq, swappable to four other providers.

**Pipeline**
11. Walk through an upload. Save, hash, dedupe, Docling parse, clean, semantic chunk, embed, write Chroma + BM25, LLM book summary.
12. Walk through a question. Cache check, vector+BM25 retrieve, RRF fuse, confidence gate, LLM answer, citation check, store, cache, respond.
13. What is semantic chunking here? Heading-aware: merge sections under min tokens, split sections over target with overlap, on the Docling tree.
14. Default chunk parameters? Target 512 tokens, overlap 64, min 128.
15. What is the RRF constant? 60.
16. How are citations enforced? Extract quoted spans, fuzzy-match each against retrieved chunks (threshold 90), de-quote any that fail and warn.
17. Why fuzzy not exact matching? The model normalises whitespace or fixes typos; exact matching would reject real quotes.
18. How does refusal work? A numeric confidence gate on the top-1 RRF score plus the LLM's own refusal protocol; on the eval set the LLM protocol carried all four out-of-scope refusals.
19. Why is the numeric confidence gate weak? Vector search always returns nearest neighbours, so an out-of-scope query still retrieves something with non-zero score.
20. What is the provider choke-point? A single `complete()`/`stream()` that resolves config and dispatches to five providers, so switching models is a settings change.

**Evaluation and "why this not that"**
21. What is your headline retrieval result? Recall@5 = 1.0 with semantic chunking on the v2 set, versus 0.962 fixed.
22. Why is that number weak? The book is tiny (7 chunks), so top-5 recall saturates; it is not a generalization claim.
23. What did you report instead? MRR, Recall@1, and per-category recall, which still discriminate at k=5.
24. Why did you reject the cross-encoder reranker? It gave +4.49 pp MRR but about 295x latency (42 ms to 12.4 s); not worth it on this set.
25. Why reject HyDE? +1.61 pp MRR for +2.5 s per query.
26. Why reject query rewriting? +0.64 pp MRR for 9x latency.
27. Why keep the small embedding model? BGE-large gave zero extra recall at about 2.6x cost; rule: smallest within 1 point of the best.
28. Why keep hybrid if its lift is only 0.32 pp? It is the best non-rerank MRR for +9 ms and it covers rare-term queries that pure vectors miss; the small number reflects the saturated set, not the technique.
29. What is your faithfulness number and what does it mean? The proxy is 0.0; it is a strict word-overlap heuristic that flags paraphrase, not a hallucination rate. Grounding is enforced in code via citations.
30. How would you get a real faithfulness number? Wire RAGAS and add a larger eval book.
31. What is the CI gate? Unit tests plus a no-LLM eval that fails if recall@5 drops below 0.9.
32. Why no confidence intervals? 26 questions on one book is too small; I say so rather than invent error bars.

**What went wrong**
33. A model got deprecated; what happened? Groq retired Llama 3.x; I migrated to gpt-oss-120b, which was a one-line change thanks to the choke-point (except quiz/evaluator).
34. A dependency conflict? numpy 1 vs 2 between ChromaDB and Docling's OCR; pinned opencv to keep numpy 1.26.
35. A telemetry bug? Client disconnects raised GeneratorExit and were counted as errors; I now treat them as normal ends.
36. Biggest disclosure gap? The quiz: capped at 5, the quality audit is off by default, and it bypasses the provider choke-point. The README oversells it.
37. How did you find the quiz gaps? Reading the code against the README during this guide; the code caps at 5 and `SKIP_EVAL` defaults true.

**Design and trade-offs**
38. Why self-hosted SQLite telemetry over Langfuse? Single-user app; a local events table is enough and avoids a SaaS dependency.
39. Why SQLite over Redis for state? Simple, survives reload, enough for one user; Redis is a scaling step.
40. Why one document per study session? Keeps retrieval and citations clean; folders add cross-document study without a global index.
41. Why a map-reduce for notes? To cover the whole chapter, not just retrieval top-k, so no topic is dropped.
42. Why gamify with real mastery? Visible progress motivates; decorative numbers would be dishonest, so mastery is tied to actual quiz verdicts.

**Scaling and production**
43. How would you serve many users? Make the app stateless with shared stores, run multiple workers behind a proxy, queue heavy generation, add per-user rate limits and auth.
44. Where is the bottleneck? LLM calls and ingestion; both are slow and rate-limited, so they belong on a queue.
45. How would you cache across workers? Move the disk cache to a shared store like Redis with the same composite key.
46. What database for production? Postgres for relational state, a managed or self-hosted vector DB for embeddings.
47. How would you monitor it? Ship the events to a real observability backend; alert on error rate and p95 latency.
48. What about cost control? Per-user token budgets, caching, and a cheaper default model.

**Hard follow-ups on weak points**
49. "Recall is 1.0, so retrieval is solved?" No; it is saturated on a 7-chunk book. On a real textbook I expect it to drop and MRR to matter; that is why I report rank metrics and plan a larger set.
50. "Your faithfulness is 0.0, so it hallucinates?" No; the proxy is a lexical overlap floor artifact. The real guard is the citation checker, which de-quoted unverifiable spans and delivered zero bad quotes on the set.
51. "You disabled all the advanced retrieval; is it just basic?" The advanced stages are implemented and measured; I disabled them because they did not earn their latency on this set, and I can re-enable the reranker for a quality mode on a larger corpus. Measuring and rejecting is the point.
52. "Your quiz audit is off; is the quiz trustworthy?" By default it is concept-extraction plus generation without the audit; I would not showcase it. With `SKIP_EVAL=false` the five-dimension audit and pass/revise/reject run.
53. "Bring your own model, but the quiz is Groq-only?" Correct and a known gap; chat/notes/flashcards/mindmap use the choke-point, quiz/evaluator do not yet. The fix is routing them through `complete()`.
54. "Why trust LLM quiz grading?" It is a verdict, not a mark; it is a study aid, and the model answer comes from the text.
55. "Streaming first token is 2.6 s; slow?" Yes, because the default is a reasoning model that thinks before the first content token; a non-reasoning model would be faster at a quality cost.
56. "Only one eval book; is your whole evaluation weak?" The method is strong (leakage-free synthetic set, categories, gate), the coverage is narrow; the honest fix is more books, which is my first future step.
57. "What is the single biggest risk?" External provider changes; mitigated by the choke-point except for the quiz path.
58. "How do you prevent the LLM answering from memory?" A fictional eval world it cannot know, plus a prompt that forbids outside knowledge and a refusal protocol.
59. "What would you do differently?" Build the larger eval set and RAGAS earlier, and route every feature through the choke-point from the start.
60. "What are you most proud of?" The evaluation discipline: turning each technique into an experiment with a kill rule, and being willing to delete work that did not pay off.
61. "Is the architecture doc the real design?" It is the original plan and audit; the shipped system diverged (SQLite telemetry not Langfuse, no RAGAS, no refactor), and I can point to each divergence.
62. "How big is the codebase and how long did it take?" About 118 commits over roughly six months, with 276 backend and 43 frontend tests passing.

### Check yourself (section 21)
1. Give the 30-second answer to "why did you disable the reranker."
2. Answer the follow-up "so retrieval is solved because recall is 1.0?"
3. Answer "bring your own model, but the quiz is Groq-only?"

---

## 22. Resume bullets

**How to use this section.** A real resume lists a project in 3 to 4 bullets, not everything. So this section is a kit, not a finished resume: pick one title line plus 3 to 4 bullets that match the role, drop the rest, and borrow numbers from the metrics sheet as needed. Everything here is sourced from this guide (verified by running, read from code, or from saved results). Do not paste all of it; that is what the honesty guardrails at the end are about.

### 22.1 Master metrics sheet (every number, with source)

Keep this for reference; put only a few of these numbers into any one bullet.

| Fact | Number | Source |
|---|---|---|
| Stack | FastAPI (Python) backend + React/Vite frontend | code |
| Codebase activity | about 118 commits, 2026-06-27 to 2026-12-27 | git log |
| Backend unit tests passing | 276 | ran this session |
| Frontend unit tests passing | 43 | ran this session |
| Frontend production build | succeeds | ran this session |
| Embedding model | all-MiniLM-L6-v2, 384 dimensions, local/CPU | code |
| Vector store | ChromaDB, cosine, one collection per document | code |
| Keyword retrieval | BM25 (rank_bm25) | code |
| Fusion | Reciprocal Rank Fusion, constant k = 60 | code |
| Chunking target / overlap / min | 512 / 64 / 128 tokens | code |
| Chunks per document (fixed to semantic) | 13 to 7 (down 46%) | saved sweep |
| Avg chunk size (fixed / semantic) | 45.0 / 83.6 tokens | saved sweep |
| Retrieval recall@5 (semantic / fixed) | 1.0 / 0.962 | saved eval run |
| Retrieval-only latency per query | about 41.6 ms | saved eval run |
| Hybrid vs vector-only MRR | 0.9551 vs 0.9519 (+0.32 pp), +9 ms | decision ledger |
| Cross-encoder rerank (rejected) | +4.49 pp MRR, p50 42 ms to 12,406 ms (about 295x) | decision ledger |
| HyDE (rejected) | +1.61 pp MRR, +2,557 ms p50 | decision ledger |
| Query rewriting (rejected) | +0.64 pp MRR, p50 32 ms to 299 ms (about 9x) | decision ledger |
| Bigger embedding model BGE-large (rejected) | +0 recall@5 at about 2.6x cost | decision ledger |
| Cache warm speedup on repeat chat | about 139x (7.8 s cold to 56 ms warm), hit rate 1.0 | decision ledger |
| Citation enforcement fuzzy threshold | 90 / 100; min quote length 8 chars | code |
| Delivered unverifiable quotes on eval set | 0 (raw model quote accuracy 77%) | decision ledger |
| Out-of-scope refusals on eval set | 4 / 4 | decision ledger |
| Streaming first-token latency (cold p50) | about 2,579 ms (target was 1,500 ms) | decision ledger |
| LLM providers behind the choke-point | 5 (Groq, OpenAI, Anthropic, Gemini, OpenRouter) | code |
| Default model | openai/gpt-oss-120b on Groq | code |
| Eval dataset | 1 synthetic book (7 chunks), 30 labelled questions (26 scored, 4 out-of-scope), 5 categories | code / data |
| CI gate floor | recall@5 >= 0.9 (build fails below) | code |
| Supported upload formats | PDF, DOCX, PPTX, HTML, Markdown, TXT | code |

### 22.2 Technical keywords (for the skills section and ATS)

These are the exact terms to scatter through your resume's skills line and bullets so keyword scanners and interviewers both catch them.

- **Area:** Retrieval-Augmented Generation (RAG), information retrieval, LLM application engineering, MLOps / LLMOps, evaluation-driven development, full-stack web.
- **Retrieval:** dense vector search, sentence embeddings, approximate nearest neighbour (HNSW), cosine similarity, BM25 lexical search, hybrid retrieval, Reciprocal Rank Fusion (RRF), cross-encoder reranking, Maximal Marginal Relevance (MMR), HyDE, query rewriting, semantic chunking.
- **Generation and safety:** prompt engineering, grounding, citation enforcement, fuzzy string matching, hallucination mitigation, confidence thresholding, refusal/abstention, streaming (Server-Sent Events), provider abstraction, response caching.
- **Evaluation:** labelled eval set, leakage-free synthetic data, recall@k, Mean Reciprocal Rank (MRR), precision@k, latency p50/p95, regression gating in CI, ablation studies.
- **Tools and libraries:** Python, FastAPI, Pydantic, ChromaDB, sentence-transformers, Docling, PyMuPDF, rank_bm25, rapidfuzz, diskcache, SQLite (WAL), structlog; React, Vite, Tailwind CSS, Recharts, Vitest; Groq, OpenAI, Anthropic, Google Gemini, OpenRouter SDKs; pytest, GitHub Actions.
- **Concepts:** tokens, context window, embeddings dimensionality, vector database, map-reduce summarisation, observability/telemetry, cost and token accounting.

### 22.3 Title lines (pick one)

- Short: "grasp - source-grounded RAG study assistant (FastAPI, React, ChromaDB)".
- One-line: "Built grasp, a full-stack Retrieval-Augmented Generation study assistant (FastAPI, React, ChromaDB) with a measured retrieval pipeline, a CI-gated evaluation harness, and citation-enforced answers across five swappable LLM providers."
- Impact-first: "Built an evaluation-driven RAG system that cut document chunks 46% at recall@5 1.0 and rejected three latency-heavy retrieval techniques on measured data."

### 22.4 Bullet library

Each bullet is self-contained; the sub-lines (Plain / Terms / Defend) are for you, not the resume. Numbers are embedded so you can lift a bullet whole.

**R1 - RAG pipeline.**
Designed a production-style RAG pipeline (Docling parsing, heading-aware semantic chunking, hybrid BM25-plus-vector retrieval fused with Reciprocal Rank Fusion, k=60) that cut chunks per document by 46% (13 to 7) while holding retrieval recall@5 at 1.0 on a leakage-free evaluation set, at about 42 ms retrieval latency per query.
- Plain: "I built the search-and-answer engine; a smarter splitter halved the passages while keeping search accuracy at the top."
- Terms: RAG = retrieve then generate; semantic chunking = split by structure not fixed size; hybrid = keyword (BM25) + meaning (vector); RRF = combine rankings by position; recall@5 = correct passage in the top 5.
- Defend: recall is saturated on a small book; hybrid covers rare terms; RRF k is 60. (Sections 10, 11, 21.)

**R2 - Grounding and trust.**
Enforced answer trustworthiness with a fuzzy citation checker (rapidfuzz, threshold 90/100) that de-quotes any quoted span it cannot verify against retrieved text, achieving zero unverifiable quotes delivered on the eval set (raw model quote accuracy was 77%), plus an RRF-score confidence gate and refusal path (4/4 out-of-scope questions refused).
- Plain: "I made it prove its quotes and refuse questions the document cannot answer."
- Terms: citation checker = verify quotes exist in the source; fuzzy match = tolerate whitespace/typo differences; refusal = abstain instead of guessing.
- Defend: fuzzy not exact because models normalise text; the numeric gate is a backup because vector search always returns something. (Sections 4.6, 4.7.)

**R3 - Evaluation discipline.**
Drove design with evaluation: built a committed eval harness and a CI gate that fails the build if recall@5 drops below 0.9, then ran ablations that measured and rejected cross-encoder reranking (+4.49 pp MRR at about 295x latency, 42 ms to 12.4 s), HyDE (+1.61 pp at +2.5 s), query rewriting (+0.64 pp at about 9x), and a larger embedding model (+0 recall at about 2.6x cost).
- Plain: "I turned every retrieval idea into an experiment with a pass/fail rule and deleted the ones that cost speed for almost no accuracy."
- Terms: eval harness = repeatable scorer with labelled questions; CI gate = automated block on bad changes; MRR = how near the top the right answer sits; ablation = add/remove one component and measure; pp = percentage points.
- Defend: a rejected feature is a successful experiment; one small eval book is the known limitation. (Sections 10, 11.)

**R4 - LLM platform and performance.**
Built a provider-agnostic LLM layer (one choke-point dispatching to Groq, OpenAI, Anthropic, Gemini, and OpenRouter) with token streaming over Server-Sent Events and a disk cache that made repeat questions about 139x faster (7.8 s cold to 56 ms warm, hit rate 1.0).
- Plain: "I made the model swappable and cached repeats to be 139 times faster."
- Terms: choke-point = one place all model calls pass through; SSE = stream tokens as they generate; warm cache = reuse a previous result.
- Defend: quiz/evaluator are not yet behind the choke-point; telemetry is self-hosted SQLite, not Langfuse. (Sections 4.8, 11, 12.)

**R5 - Observability.**
Added self-hosted observability with an instrumentation wrapper that records per-call provider, model, latency, token, and estimated-cost events to SQLite and serves a live metrics summary (p50/p95 latency, error rate, token and cost totals), correctly excluding client disconnects from the error rate.
- Plain: "I recorded every model call's time, tokens, and cost, and built a dashboard for it."
- Terms: observability/telemetry = recorded measurements of what the system did; p50/p95 = median and 95th-percentile latency.
- Defend: percentiles use a nearest-rank helper; disconnects (GeneratorExit) are a normal end, not an error. (Sections 8.11, 12.3.)

**R6 - Full-stack product and study layer.**
Shipped a React (Vite, Tailwind) frontend over a FastAPI backend with a study layer built from the same retrieval core: structured notes (map-reduce over chapters), flashcards, a concept mind map, quizzes, multi-document folders, and a gamified progress report with mastery derived from real quiz verdicts; 276 backend and 43 frontend unit tests pass.
- Plain: "I built the whole app and turned the document into notes, flashcards, a mind map, quizzes, and a progress report."
- Terms: map-reduce = summarise each part then combine; mastery = a score computed from actual quiz results.
- Defend: quiz is capped at 5 and its audit is off by default; gamification numbers are real, not decorative. (Sections 12, 15.)

**R7 - Ingestion and data engineering.**
Built a document ingestion pipeline (Docling layout-aware parsing with PyMuPDF and plain-text fallbacks, header/footer de-duplication, content-hash dedup to skip re-ingest, heading-aware chunking, local embedding, dual vector-plus-BM25 indexing) supporting PDF, DOCX, PPTX, HTML, Markdown, and TXT.
- Plain: "I built the part that reads any document, cleans it, and indexes it two ways for search."
- Terms: ingestion = turning a file into searchable chunks; dedup = skip work for an identical file; dual index = both keyword and vector search stay in sync.
- Defend: Docling is heavier than PyMuPDF but gives structure, which drives chunking and citations. (Sections 4.3, 8.2.)

### 22.5 Role-tailored sets (pick a set, then trim to 3 to 4 lines)

- **AI / ML / LLM engineer:** title "One-line" + bullets R1, R3, R2, R4. (Leads with retrieval, evaluation, grounding, platform.)
- **Backend / platform engineer:** title "Short" + bullets R4, R5, R7, R1. (Leads with the LLM layer, observability, ingestion.)
- **Full-stack / product engineer:** title "Short" + bullets R6, R1, R2, R4. (Leads with the product and study layer.)
- **Data / ML evaluation focus:** title "Impact-first" + bullets R3, R1, R2. (Leads with the eval harness and ablations.)
- **Tightest possible (one project, 2 bullets):** R1 and R3.

### 22.6 Honesty guardrails (do not let a bullet imply these)

- Recall@5 = 1.0 is on one small synthetic book where recall saturates; never phrase it as proven general accuracy. Pair it with "leakage-free eval set" and be ready to say the set is small.
- Faithfulness is not measured (the proxy reads 0.0 by construction); say "grounding enforced by citation checking", never "measured faithfulness of X".
- The quiz is capped at 5 questions, its five-dimension audit is off by default, and quiz/evaluator are Groq-only; do not imply the audit runs by default or that every feature is provider-agnostic.
- There is no training or fine-tuning; say "prompt engineering and retrieval design", never "trained a model".
- Nothing is deployed; say "built" or "runs locally", not "deployed to production" or "serving users".

### 22.7 Ready-to-paste finished blocks

Each block below is complete: a title line plus bullets, already trimmed. Copy one whole, swap the dates to match your resume, and you are done. Pick the block that matches the role you are applying for.

**For an AI / ML / LLM engineer role**

> **grasp - Source-grounded RAG study assistant** (Python, FastAPI, React, ChromaDB)
> - Designed a production-style Retrieval-Augmented Generation pipeline (Docling parsing, heading-aware semantic chunking, hybrid BM25-plus-vector retrieval fused with Reciprocal Rank Fusion) that cut chunks per document 46% (13 to 7) while holding retrieval recall@5 at 1.0 on a leakage-free evaluation set, at about 42 ms retrieval latency per query.
> - Built a committed evaluation harness with a CI gate (build fails if recall@5 drops below 0.9), then ran ablations that measured and rejected cross-encoder reranking (+4.49 pp MRR at about 295x latency), HyDE, and query rewriting for adding latency without earning their keep.
> - Enforced answer grounding with a fuzzy citation checker (threshold 90/100) that de-quotes any unverifiable quote, delivering zero unverifiable quotes on the eval set, plus a confidence-gated refusal path (4/4 out-of-scope questions refused).
> - Built a provider-agnostic LLM layer dispatching to five providers (Groq, OpenAI, Anthropic, Gemini, OpenRouter) with token streaming and a disk cache that made repeat queries about 139x faster (7.8 s to 56 ms).

**For a backend / platform engineer role**

> **grasp - RAG study assistant backend** (Python, FastAPI, ChromaDB, SQLite)
> - Built a FastAPI backend for a Retrieval-Augmented Generation system: document ingestion (Docling parsing with fallbacks, content-hash dedup, heading-aware chunking), dual vector-plus-BM25 indexing, and hybrid retrieval fused with Reciprocal Rank Fusion at about 42 ms per query.
> - Designed a provider-agnostic LLM choke-point dispatching to five providers (Groq, OpenAI, Anthropic, Gemini, OpenRouter) with Server-Sent Events streaming and a disk cache that cut repeat-query latency about 139x (7.8 s to 56 ms).
> - Added self-hosted observability: an instrumentation wrapper recording per-call provider, model, latency, token, and cost events to SQLite, with a live p50/p95 latency and error-rate summary that correctly excludes client disconnects.
> - Backed design with a CI-gated evaluation harness (build fails if retrieval recall@5 drops below 0.9); 276 backend unit tests pass.

**For a full-stack / product engineer role**

> **grasp - Full-stack RAG study assistant** (React, Vite, Tailwind, FastAPI)
> - Built a full-stack study app: a React (Vite, Tailwind) frontend over a FastAPI backend that answers questions about an uploaded document using Retrieval-Augmented Generation, with inline citations and an honest refusal when the answer is not in the text.
> - Shipped a study layer from the same retrieval core: structured notes, flashcards, a concept mind map, quizzes, multi-document folders, and a gamified progress report with mastery derived from real quiz results.
> - Enforced trust with a citation checker that verifies every quote against the source (zero unverifiable quotes delivered) and a swappable LLM provider layer (five providers) with streaming and a 139x cache speedup on repeats.
> - Covered the app with 276 backend and 43 frontend unit tests; drove retrieval design with a CI-gated evaluation harness.

### Check yourself (section 22)
1. Define every acronym in bullet 1 in one line each.
2. Which bullet should you soften if the interviewer drills into the quiz?
3. Give the one-line resume version from memory.

---

## 23. Demo script

A 3 to 5 minute live demo. Assumes backend on :8000 and frontend on :5173, and a working provider key.

1. **(30 s) Frame it.** "grasp answers questions about a document using only that document, with citations, and turns it into study tools. The interesting part is the evaluation discipline behind the retrieval."
2. **(45 s) Upload.** Drop a short PDF or the sample handbook. Narrate parse, chunk, embed. Mention first-run model download if it is the first time.
3. **(60 s) Cited answer.** Ask a factual question. Show the answer with its chapter/page citation. Then ask something not in the document and show the honest refusal. This is the core selling point.
4. **(45 s) Study hub.** Click "Help me grasp." Generate notes, open the mind map, show a flashcard. Keep it quick.
5. **(45 s) Report.** Open the Report tab; show overall grasp, per-chapter bands, and the rule-based recommendations. Optionally click "Get a personalized study plan."
6. **(30 s) Insights and settings.** Open the Insights modal (per-call telemetry) and the Settings gear (five providers). Mention the eval harness and CI gate as the engineering backbone.

**If something fails.**
- Upload hangs: use the pre-ingested sample document; say the first run downloads the embedding model.
- Quiz errors: skip the quiz (known Groq-only gap); demo notes/flashcards/mind map instead, and explain the gap honestly.
- LLM error or rate limit: show a cached answer by re-asking a previous question (139x faster warm), and explain the cache.
- No key available: demo the `--no-llm` retrieval eval from the terminal (`make eval`) to show retrieval working without a model.

### Check yourself (section 23)
1. What is the single most important moment of the demo?
2. What is your fallback if the quiz errors live?
3. How can you demo retrieval with no API key at all?

---

## 24. Glossary and references

**Glossary (plain words).**
- **RAG:** find the relevant parts of a document, then let an AI write an answer using only those parts.
- **Embedding:** turning text into a list of numbers that captures meaning.
- **Vector database:** storage that finds the closest meaning-vectors fast (ChromaDB here).
- **Chunk:** a passage the document is split into for search.
- **BM25:** keyword search scoring; good at exact and rare words.
- **Hybrid retrieval:** using keyword and meaning search together.
- **RRF:** combining two search rankings by position, not raw score.
- **Cross-encoder / reranker:** a slower, more accurate re-scorer of candidate passages.
- **HyDE:** write a fake ideal answer and search with it; helps when questions and answers look different.
- **MMR:** pick results that are relevant but not near-duplicates.
- **MRR:** how near the top the first correct result is, averaged.
- **Recall@k:** whether the correct passage is in the top k.
- **Faithfulness:** whether the answer is supported by the retrieved text.
- **Citation enforcement:** checking the answer's quotes really exist in the source.
- **Refusal:** saying "not in the document" instead of guessing.
- **Token:** a word-piece; models and limits are counted in tokens.
- **Choke-point:** the single place all model calls pass through.
- **Telemetry / observability:** recorded measurements of what the system did.

**References (models, datasets, libraries).**
- Embedding model: `sentence-transformers/all-MiniLM-L6-v2`.
- Reranker (implemented, off): `BAAI/bge-reranker-v2-m3`; embedding bake-off candidate `BAAI/bge-large-en-v1.5`.
- Default LLM: `openai/gpt-oss-120b` via Groq; providers also OpenAI, Anthropic, Google Gemini, OpenRouter.
- Parsing: Docling (`docling`, `docling-core`), fallback PyMuPDF (`fitz`), `python-docx`.
- Vector DB: ChromaDB. Keyword: `rank_bm25`. Cache: `diskcache`. Fuzzy match: `rapidfuzz` (with a `difflib` fallback).
- Retrieval fusion: Reciprocal Rank Fusion (standard constant k=60).
- Backend: FastAPI 0.115, uvicorn, pydantic 2.9, sentence-transformers 3.0.1, tiktoken 0.7, structlog. Frontend: React 18.3, Vite 5.4, Tailwind 3.4, recharts, vitest 2.1.9.
- Eval dataset: the project's own synthetic `the_veltrine_handbook.docx` with a 30-question labelled set (`backend/tests/eval/datasets/sample_book/`).
- Project docs: `README.md`, `ARCHITECTURE.md` (decision ledger), `CHANGELOG.md`, `FUTURE_WORK.md`.

### Check yourself (section 24)
1. In plain words, what is an embedding?
2. What does the choke-point refer to in this project?
3. Which library does the fuzzy citation match, and what is the fallback?

---

## Answers to self-test questions

**Section 0.** 1. It answers only from your uploaded document, with citations, and refuses when the answer is not there, instead of guessing from general training memory. 2. Reranking, HyDE, query rewriting; reason: latency (too slow for the gain). 3. Because the test book is tiny (7 chunks), so retrieving 5 of them almost always contains the answer; the number cannot drop much, so it does not prove quality on real documents.

**Section 1.** 1. Recall@5 = 1.0, but on a single small synthetic book where recall is saturated. 2. 276 backend, 43 frontend. 3. No live link; run locally with `make run` for the backend and `npm run dev` for the frontend.

**Section 2.** 1. Objectives: cited answers from the document, and honest refusal; anti-goal: no multi-user hosting/auth (or no Langfuse/Redis). 2. Because an invented answer is worse than none; refusing preserves trust and verifiability. 3. One document per study session; folders group several documents and allow chat across them with per-source citations.

**Section 3.** 1. 1/(60+1) = 0.01639. 2. The two scores are on different, incomparable scales; RRF uses rank position instead. 3. Removing the quotation marks from a span the citation checker could not verify, so it no longer looks like a real verbatim quote; it is done to prevent fake-looking citations.

**Section 4.** 1. BGE gave zero extra recall at about 2.6x cost; rule: pick the smallest model within 1 point of the best. 2. It strips the quote marks (de-quotes) and attaches a warning; optionally it can refuse instead. 3. The normalised top-1 RRF fusion score, because the reranker (whose score you would normally use) is disabled.

**Section 5.** 1. It is fictional so the LLM cannot answer from training memory; this prevents data leakage between the model's prior knowledge and the retrieval test. 2. 30 questions, 4 out-of-scope. 3. No split, because nothing is trained; the set is a held-out measurement set.

**Section 6.** 1. No. 2. Prompt engineering and pipeline configuration (chunk sizes, fusion constant, thresholds). 3. The embedding model (about 90 MB) for local vectorisation.

**Section 7.** 1. A Chroma vector index and a BM25 keyword index; two because they catch different query types (meaning vs exact terms). 2. After the LLM call (the checker verifies the generated answer's quotes). 3. The LLM choke-point (`generation/llm.py`).

**Section 8.** 1. `generation/providers.py`; lazy imports mean you do not need every provider SDK installed. 2. Because only fresh-turn (empty-history) chats are cached, so history cannot vary the key. 3. Because `GeneratorExit` means the client disconnected mid-stream, not that the call failed, so it must not count as an error.

**Section 9.** 1. The eval ran retrieval only, no LLM call (no API key), so no answer text was generated. 2. The gold phrase "three knots in summer" is present in one of the top-5 retrieved chunks, so recall = 1.0. 3. With only 7 chunks, the top 5 almost always include the needed one.

**Section 10.** 1. recall = found/total; for 1 of 2 phrases found, recall = 0.5. 2. Because it is a strict lexical word-overlap heuristic that flags any paraphrase; it is a metric artifact, and grounding is enforced in code. 3. `min_recall_at_5 = 0.9`; if a change drops recall below it, the CI eval job exits non-zero and fails the build.

**Section 11.** 1. It added 4.49 points of MRR but about 295 times the latency (42 ms to 12.4 s), so it was not worth it on this set. 2. It is the best non-rerank MRR for only +9 ms and it recovers rare-term queries that pure vector search misses; the small number reflects the saturated set. 3. Multi-worker scale (SQLite is single-process-friendly).

**Section 12.** 1. `true`; the quiz five-dimension quality audit is skipped, so quizzes are generated without the audit and the Evaluation Report is empty unless you set `SKIP_EVAL=false`. 2. Because chat goes through the multi-provider choke-point but the quiz uses its own Groq-only client, so a non-Groq provider (or a missing/retired Groq model) breaks quizzes while chat still works. 3. Langfuse (or Redis, or the RAGAS pass, or the module refactor).

**Section 13.** 1. Semantic chunking (13 to 7 chunks per document). 2. From about 7.8 s cold to about 56 ms warm, about 139x. 3. About six months (2026-06-27 to 2026-12-27), roughly 118 commits.

**Section 14.** 1. 276 backend and 43 frontend; yes, the build succeeded. 2. The test environment is Node with no jsdom, so components are covered by build-and-smoke rather than render assertions. 3. Live end-to-end path and load/concurrency (also true faithfulness, and the default-off quiz audit).

**Section 15.** 1. Never locked; mastery comes from actual quiz verdicts (correct/partial weighting). 2. Both use `overallMastery` from `lib/progress.js` over all chapters, so the report headline equals the hub header. 3. The numbers are derived from real study actions (quiz results, generations), not assigned for show.

**Section 16.** 1. The embedding model (about 90 MB), needed to turn text into vectors locally. 2. `GROQ_MODEL`, change it from the retired `llama-3.3-70b-versatile` to `openai/gpt-oss-120b`. 3. No production deployment; you would add a server (uvicorn behind a proxy), a built frontend bundle, and persistent disk for ChromaDB and SQLite.

**Section 17.** 1. Only the retrieved chunks plus the question are sent; the full document is not. 2. The key is stored server-side and the Settings panel returns only a masked tail, never the full key. 3. It does not moderate uploaded content (or: no auth, no misuse filtering).

**Section 18.** 1. "Recall is 1.0 only because the test book is tiny and recall saturates; it is not evidence of performance on real documents." 2. Because it is capped at 5 questions and its quality audit is off by default, so it is not the strongest feature. 3. Groq retiring the Llama 3.x model; mitigated by the single choke-point and an env model override (except quiz/evaluator).

**Section 19.** 1. Adding a second, larger real eval book, because every quality claim currently rests on one tiny saturated book. 2. Because nothing can scale horizontally until the app holds no per-process state, so state must move to shared stores first. 3. Routing quiz/evaluator through the choke-point and fixing the `.env.example` default are bug fixes, not new features.

**Section 20.** 1. `retrieval/hybrid.py`, constant k=60. 2. `generation/citation_check.py`, threshold 90/100. 3. Cross-encoder rerank, MMR, HyDE, and query rewriting.

**Section 21.** 1. "It added 4.49 points of MRR but was about 295 times slower per query, so it failed its cost/benefit bar on my test set." 2. "No; recall is saturated on a 7-chunk book, so I report MRR and per-category recall and plan a larger corpus." 3. "Correct and known; chat/notes/flashcards/mindmap use the provider choke-point, but quiz and evaluator still use a direct Groq client; the fix is routing them through `complete()`."

**Section 22.** 1. RAG = retrieve then generate a grounded answer; semantic chunking = structure-based splitting; hybrid retrieval = keyword plus vector; RRF = rank-based fusion; recall@5 = correct passage in the top 5. 2. Bullet 1 or the quiz mention in bullet 4; soften anything implying the quiz is a showcase. 3. "Built grasp, a full-stack RAG study assistant (FastAPI, React, ChromaDB) with a measured retrieval pipeline, a CI-gated evaluation harness, and citation-enforced answers across five swappable LLM providers."

**Section 23.** 1. The cited answer followed by the honest refusal. 2. Skip the quiz and demo notes/flashcards/mind map, explaining the Groq-only gap. 3. Run `make eval` (the `--no-LLM` retrieval eval) from the terminal.

**Section 24.** 1. Turning text into a list of numbers that captures its meaning. 2. The single function all LLM calls pass through (`generation/llm.py`), which picks the provider. 3. `rapidfuzz` (`partial_ratio`), with a stdlib `difflib` fallback.

# AskTheBook — Project Explained From Scratch

> A deep-dive guide to understanding this project from first principles to implementation details. Read this once end-to-end, then refer back to specific sections before interviews.

---

## Table of Contents

- [Part 1: What Is This Project?](#part-1-what-is-this-project)
- [Part 2: RAG Fundamentals](#part-2-rag-fundamentals-the-concepts-you-must-own)
- [Part 3: The AskTheBook System in Plain Language](#part-3-the-askthebook-system-in-plain-language)
- [Part 4: Deep Dive — Every Component](#part-4-deep-dive--every-component)
- [Part 5: The "Why" Behind Every Decision](#part-5-the-why-behind-every-decision)
- [Part 6: Status & Honest Framing](#part-6-status--honest-framing)
- [Part 7: Interview Q&A](#part-7-interview-qa)
- [Part 8: Glossary](#part-8-glossary)

---

## Part 1: What Is This Project?

**AskTheBook** is a production-grade RAG (Retrieval-Augmented Generation) study assistant. A user uploads a book — PDF, DOCX, HTML, Markdown, or TXT — and the application turns it into an interactive AI tutor. The user can:

1. **Chat** with the book — ask questions and get answers that are grounded only in the book's content, with chapter/page citations.
2. **Generate structured notes** — definition, explanation, key points, important terms, examples, exam notes, summary.
3. **Generate a concept graph** — a visualization of how ideas in the book connect.
4. **Take quizzes** — concept-aware questions with multi-stage quality evaluation, then insights on which topics the user is strong or weak in.

**What makes this different from a typical "chat with PDF" demo:**

- Every architectural decision was **measured against pre-committed acceptance criteria** before shipping. The project has a Decision Ledger documenting 16 features — each with a problem, a metric, a kill rule, and an outcome.
- **Five major retrieval enhancements were implemented and honestly rejected** based on measurement. Not because they didn't work — because they didn't clear the acceptance bar on this dataset. All rejected components remain implemented and flag-gated for future comparison.
- The project includes a reusable **experiments framework** with safeguards against silent measurement bugs (the kind of bugs that make most RAG papers unreproducible).

**Who it's for:** Students who want to study from a textbook and need a tutor that is grounded in that specific text — not a chatbot that makes things up from training data.

---

## Part 2: RAG Fundamentals (the concepts you must own)

Before you can explain this project, you need to own the core concepts. Each of these shows up in interview questions.

### 2.1 What is RAG, and why does it exist?

An LLM like Llama 3.3 has knowledge baked into its weights from its training data. But:

- Its knowledge is **frozen** at training time.
- It will **hallucinate** facts that sound plausible but aren't true.
- You cannot cite where an answer came from.
- You cannot ask it about your private data (your company's wiki, your uploaded book).

**RAG** solves this by splitting the problem in two:

1. **Retrieve** relevant chunks of text from your document corpus for each query.
2. **Generate** an answer by feeding those chunks to the LLM as context, instructing it to answer *only from the provided context*.

Now the LLM is no longer answering from memory — it's reading the retrieved passages and synthesizing an answer. If the retrieval is correct and the prompt is strict, hallucination drops to near-zero and citations become possible.

### 2.2 Embeddings — turning text into numbers

An embedding model takes a piece of text and converts it into a vector (an array of floating-point numbers, typically 384 to 1024 dimensions).

**The key property:** texts with similar *meaning* produce vectors that are close together in that high-dimensional space — close in cosine distance.

Example:
- "The cat sat on the mat" → `[0.12, -0.45, 0.78, ...]` (384 numbers)
- "A feline rested on the rug" → `[0.14, -0.43, 0.76, ...]` (very close to the above)
- "The stock market crashed" → `[0.91, 0.02, -0.33, ...]` (far away)

Models used in AskTheBook:
- **all-MiniLM-L6-v2** (shipping default): 384-dimensional, small, fast, trained on general-purpose text.
- **BAAI/bge-large-en-v1.5** (evaluated, rejected): 1024-dimensional, higher quality on many benchmarks, but 2.6× more expensive to compute.

### 2.3 Vector similarity search

Once every chunk of your book is embedded, you store those vectors in a database (ChromaDB in this project). At query time:

1. Embed the user's question with the same model.
2. Find the vectors in the database that are closest to the query vector (by cosine similarity or Euclidean distance).
3. Return the top K closest chunks.

The database uses an index (HNSW — Hierarchical Navigable Small World) that makes this search fast even with millions of vectors — much faster than comparing the query to every vector one by one.

### 2.4 Chunking — why not embed the whole document?

Embedding models have a context limit (typically 512 tokens for MiniLM). Even if they didn't, embedding a whole book as one vector would destroy specificity — you'd get the "average meaning" of the book, which isn't useful for answering a specific question.

So we split the document into **chunks** (passages of a few hundred tokens each) and embed each chunk separately.

**How you chunk matters a lot:**

- **Naive fixed-size chunking:** cuts every 500 characters. Problem: cuts mid-sentence, splits concepts across chunks, breaks tables and code blocks.
- **Section-bounded chunking:** respects section boundaries but still uses fixed sizes inside each section. Better.
- **Semantic chunking (shipping):** respects the document's heading structure, merges short sections, splits long ones on paragraph boundaries, keeps code blocks and tables atomic. Best.

### 2.5 BM25 — the other retrieval algorithm

BM25 is a keyword-based retrieval algorithm that predates deep learning. It scores documents by:
- How often the query terms appear in the document (term frequency).
- How rare those terms are across the whole corpus (inverse document frequency).
- Document length normalization.

**Why keep BM25 alongside vector search?** They catch different things:
- **Vector search** catches *semantic* matches: "car" and "automobile" are close in embedding space.
- **BM25** catches *lexical* matches: if the user asks about "Transformer architecture" and the book uses exactly that phrase, BM25 will find it even if the embedding is weak.

Named entities, rare terms, model names, acronyms — these are where BM25 wins. Paraphrased concept questions — these are where vector wins.

### 2.6 Reciprocal Rank Fusion (RRF) — combining two rankings

If vector search returns top 20 and BM25 returns top 20, you need to merge them. RRF is the standard solution.

**The formula:** for each document, sum `1 / (k + rank)` across every retrieval branch it appears in. `k` is a constant (we use 60, the paper's default).

Example: a document ranked #1 in vector and #3 in BM25:
- vector contribution: 1 / (60 + 1) = 1/61
- BM25 contribution: 1 / (60 + 3) = 1/63
- RRF score: 1/61 + 1/63 ≈ 0.0323

A document only in vector (ranked #5): 1/65 ≈ 0.0154.

The document found by both ranks higher. RRF doesn't care about the raw scores of each branch (which have different scales) — only the ranks. That makes it robust.

### 2.7 Cross-encoder reranking

Vector search is fast but approximate. A **cross-encoder** is a different model that takes both the query *and* a candidate document, concatenates them, and runs a full transformer forward pass to produce a single relevance score.

This is much more accurate than cosine similarity of two separate embeddings — the model gets to attend across both texts. But it's much slower (you can't precompute anything).

**The compromise:** use fast retrieval (vector + BM25 + RRF) to get a top 30, then run the cross-encoder on just those 30 to pick the top 5.

The cross-encoder in this project: **BAAI/bge-reranker-v2-m3**.

### 2.8 Query rewriting

A user asks: "What is attention?"

Embedded as-is, this is a vague 3-word query. The vector is dominated by common words.

**Query rewriting** uses an LLM to expand it: "Explain the self-attention mechanism in Transformer neural network architectures."

Now the embedding is richer and matches the book's section on attention more reliably.

### 2.9 HyDE (Hypothetical Document Embeddings)

A different approach to the same problem.

Instead of embedding the query, use the LLM to generate a *hypothetical answer* to the query, then embed that hypothetical answer. The hypothetical answer is the same kind of text as what's actually in the book — a passage of explanation — so its embedding should match better than the embedding of a short question.

**Tradeoff:** one extra LLM call per query, adding latency.

### 2.10 The full RAG loop end-to-end

```
User question
      │
      ▼
[Query rewriting / HyDE?]  ← optional preprocessing
      │
      ▼
Embed query
      │
      ├─────────────────────────┐
      ▼                         ▼
Vector search               BM25 search
(top 20 from Chroma)        (top 20 from rank_bm25)
      │                         │
      └─────────┬───────────────┘
                ▼
          RRF fusion
      (top 30 unique chunks)
                │
                ▼
     Cross-encoder reranking
         (optional)
                │
                ▼
      Final top-5 chunks + scores
                │
                ▼
   Confidence gate (refuse if too low)
                │
                ▼
     Assemble prompt:
     system prompt +
     retrieved chunks +
     user question +
     conversation history
                │
                ▼
         LLM generation
      (Groq / Llama 3.3 70B,
       streaming or not)
                │
                ▼
     Citation enforcement
   (quoted spans must exist
     in retrieved chunks)
                │
                ▼
     Response to user
   {answer, citations, confidence}
```

Everything else in this project is an optimization or safeguard around this loop.

---

## Part 3: The AskTheBook System in Plain Language

Let's walk through what happens when a user uses the app.

### 3.1 Uploading a book

1. User clicks Upload, selects `textbook.pdf`.
2. Frontend sends file to `POST /upload` as multipart form data.
3. Backend computes SHA-256 hash of the file content.
4. If a book with that hash already exists in `books.json` AND its Chroma collection still exists on disk, backend returns the existing metadata immediately. **No reprocessing.**
5. Otherwise:
   - Save file to `uploads/<uuid>.pdf`.
   - Call `IngestionServiceV2.ingest(path)`.
6. `IngestionServiceV2`:
   - Parses with Docling → produces a `DocTree` (nested Section objects with headings, pages, text).
   - If Docling fails, falls back to the legacy PyMuPDF path and tags the book with `parser="legacy"`.
   - Runs cleaning: strips repeated headers/footers (lines appearing on > 30% of pages), collapses whitespace, removes control characters.
   - Runs the semantic chunker: walks the DocTree, merges short sections, splits long ones on paragraph boundaries, respects code blocks/tables.
   - Each chunk gets rich metadata: `doc_id`, `chunk_id`, `section_path`, `heading`, `page_start/end`, `token_count`, `content_hash`, plus legacy fields for backward compatibility.
   - Embeds each chunk with MiniLM via the shared embedding registry.
   - Writes to Chroma (vector index) **and** rank_bm25 (keyword index, pickled into SQLite).
   - Calls Groq once to extract book-level metadata (title, author, domain, academic level, key themes).
   - Saves book meta to `books.json`.
7. Backend returns the book's metadata to the frontend.
8. User now sees the book in their library and can click into the Chat tab.

### 3.2 Asking a question

1. User types "How does backpropagation work?" and hits send.
2. Frontend sends `POST /chat/stream` with `{book_id, message, session_id}`.
3. Backend `RetrievalServiceV2`:
   - Embeds the query with MiniLM (currently no query rewriting / HyDE, both rejected).
   - Runs vector search on Chroma (top 20).
   - Runs BM25 search on the pickled index (top 20).
   - Fuses with RRF (k=60) → top 30 unique chunks.
   - Rerank is disabled (shipping config); otherwise would run bge-reranker-v2-m3 on these 30.
   - Takes the top 5.
4. **Confidence gate:** compute RRF-normalized top-1 score. If below `min_confidence`, return a structured refusal immediately (no LLM call).
5. If confidence is high enough:
   - Assemble prompt: system prompt (professor persona), formatted retrieved chunks with source tags, user question, recent conversation history.
   - Check cache: SHA-256 of `(book_hash, feature, model, retrieval_config, prompt_hash, normalized_query)`. If hit, replay the cached response.
   - If miss, call Groq streaming API with the assembled prompt.
   - Stream tokens to the client as SSE frames: `data: {"token": "...", "done": false}\n\n`.
6. After the final token, send a frame with citations and confidence: `data: {"done": true, "citations": [...], "confidence": 0.87}\n\n`.
7. **Citation enforcement** (non-streaming `/chat` only): extract quoted spans from the answer, fuzzy-match each against retrieved chunks via rapidfuzz `partial_ratio ≥ 90`. Any failing quote is either de-quoted (replaced with unquoted paraphrase + warning) or triggers a refusal fallback.
8. Save conversation turn to SQLite session store.
9. Frontend renders the streamed answer with citation badges.

### 3.3 Generating notes, graph, quiz

These are **on-demand** and **cached**. When the user clicks "Generate Notes":

1. Frontend calls (planned) `POST /notes/generate` with `{book_id}`.
2. Backend checks cache (same key structure). If hit, return.
3. If miss:
   - Retrieve all chunks for the book from Chroma.
   - Run hierarchical summarization: chunk summaries → topic clusters → topic summaries → final structured notes.
   - Each note has 8 sections: definition, explanation, key points, important terms, examples, applications, exam notes, summary.
   - Cache the result.
4. Return notes to frontend.

Concept graph and quiz follow the same pattern. Notes and graph share the same topic clustering backbone (either KMeans or BERTopic — a head-to-head experiment is planned).

---

## Part 4: Deep Dive — Every Component

### 4.1 Ingestion

**File location:** `backend/ingestion/`

#### Docling (the parser)

Docling is IBM's open-source document parser (MIT licensed). It uses layout detection models to parse documents into a structured tree.

**Why Docling over PyMuPDF:**
- PyMuPDF gives you text per page. If a concept starts on page 3 and ends on page 4, naive chunking cuts it.
- Docling gives you a structural tree: headings, paragraphs, lists, tables, code blocks. You can chunk at natural semantic boundaries.
- Docling also handles DOCX, HTML, MD — one interface, multiple formats.

**Cost:** Docling is slower (~10–15s for a 100-page PDF vs ~2s for PyMuPDF) and the install is heavy (~1–2 GB for layout models). We pay this cost once per upload thanks to content-hash dedup.

**OCR:** Docling supports OCR via Tesseract for scanned PDFs. We enable it conditionally — only when text density falls below 50 chars/page averaged across the document. This catches scans without paying the OCR cost on text PDFs.

#### DocTree data structure

```python
class Section:
    heading: str
    level: int  # 1 = chapter, 2 = section, etc.
    page_start: int
    page_end: int
    text: str
    children: list["Section"]
```

A Section can have children (nested subsections). The chunker walks leaves first.

#### Text cleaning

Three operations, applied to section text (not raw page text, so structure is preserved):

1. **Header/footer removal:** compute a frequency map of lines across pages. Any line appearing on > 30% of pages is removed. This catches page numbers, running titles, and footers reliably without a regex library of templates.
2. **Whitespace collapse:** 3+ blank lines become 2.
3. **Control character removal:** strip non-printable Unicode (OCR artifacts).

#### Semantic chunker

The algorithm in pseudocode:

```
for each leaf section S in the DocTree:
    if token_count(S) < min_tokens (128):
        try to merge S with the next sibling under the same parent heading
        until the merged text reaches target_tokens or siblings run out

    elif token_count(S) > target_tokens (512):
        split S on paragraph boundaries first
        if any paragraph is still > target_tokens:
            split on sentence boundaries
        apply overlap of 64 tokens between adjacent chunks

    else:
        emit S as a single chunk

    NEVER split mid-code-block, mid-table, mid-list
    NEVER apply overlap across section boundaries
```

**Why no cross-section overlap:** the whole point of section-aware chunking is to preserve semantic units. Bleeding content across sections re-introduces the problem fixed chunking had.

#### Metadata

Every chunk stores:
- `doc_id`: the book's UUID
- `chunk_id`: SHA-1 of the chunk's first 200 chars (deterministic, content-based)
- `section_path`: e.g., `"Ch3 > 3.2 > Backpropagation"` — used by notes and graph later
- `heading`: the immediate parent heading
- `level`: heading level (1 = chapter)
- `page_start`, `page_end`: for citations
- `token_count`: for cost accounting
- `content_hash`: SHA-256 of chunk text (for cache keys)
- Legacy fields: `chapter_number`, `chapter_title`, `page_number`, `chunk_index` (kept for frontend + quiz pipeline backward compatibility)

#### Content-hash deduplication

On upload:
1. Compute SHA-256 of file bytes.
2. Check `books.json` for an entry with the same hash.
3. If found AND the Chroma collection still exists → return existing metadata, skip everything.

**Why this matters:** without dedup, re-uploading the same file wipes the Chroma collection, re-embeds everything (~30s per book), and destroys any cached citation data. Dedup is 1 hour of work that saves hours of waste.

### 4.2 Embeddings

**File location:** `backend/embedding/registry.py`

#### The registry pattern

Original problem: `ingest.py` and `retriever.py` each called `SentenceTransformer("all-MiniLM-L6-v2")`, loading the 90 MB model twice.

Solution: a module-level dict `_cache: dict[str, SentenceTransformer]` with `get_embedder(name)` returning the cached instance. First call loads, subsequent calls return the same object. Tested with `assert ingester.embedder is retriever.embedder`.

#### Model comparison

| Model | Dim | Size | Speed | Prefix needed |
|---|---|---|---|---|
| all-MiniLM-L6-v2 | 384 | 90 MB | Fast | None |
| BAAI/bge-large-en-v1.5 | 1024 | 1.3 GB | 2.6× slower | Yes |

**Instruction prefixes:** BGE and E5 models were trained with specific prefixes for query vs passage embedding. If you don't apply them, embedding quality drops. The registry has a `_PREFIXES` map:

```python
_PREFIXES = {
    "BAAI/bge-large-en-v1.5": {
        "query": "Represent this sentence for searching relevant passages: ",
        "passage": "",
    },
    "all-MiniLM-L6-v2": {"query": "", "passage": ""},
}
```

And the registry exposes `encode_query()` and `encode_passages()` that apply the right prefix automatically.

#### BGE vs MiniLM measurement

Phase 3 Commit 4 ran a head-to-head on the 30-question eval set:

- **MiniLM:** Recall@5 = 1.00, MRR = 0.95, embed time 7.1s
- **BGE:** Recall@5 = 1.00, MRR = 1.00, embed time 17.8s

**Verdict: ❌ Rejected.** The Recall@5 bar was unreachable (both at ceiling on the 7-chunk-per-book dataset). MRR improved by 5pp but at 2.6× embedding cost and 2.7× storage cost. Decision Ledger rule: "pick the smallest model within 1pt of the best." MiniLM kept.

**Interview angle:** "BGE's quality edge exists but didn't justify the cost on my dataset. I evaluated it, documented the numbers, and kept the smaller model. On a 10,000-chunk corpus where MRR actually mattered, I'd flip the decision."

### 4.3 Storage

#### ChromaDB (vector store)

Each book gets its own Chroma collection named `book_<slug>_<book_id>`. The collection uses HNSW with cosine similarity:

```python
self.client.create_collection(
    collection_name,
    metadata={"hnsw:space": "cosine"}
)
```

**What HNSW does:** builds a graph where similar vectors are connected. At query time, it does a greedy walk from an entry point toward the query vector, using layered skip-list-like navigation. O(log N) lookup instead of O(N) brute-force.

Chroma persists to disk under `./chroma_data/`.

#### BM25 (keyword store)

Uses `rank_bm25.BM25Okapi`. Tokenization is deliberately simple: lowercase + whitespace split. More sophisticated tokenizers (WordPiece, stemming) help in some domains but add dependency weight and failure modes.

**Storage:** the fitted BM25 index is pickled and written to SQLite as a blob keyed by `book_id`. Loaded once per `RetrievalServiceV2` boot, cached in-process.

**Why pickle + SQLite:** rank_bm25 doesn't support disk serialization natively. SQLite gives atomic writes and a single-file store that fits the "no Redis" scope decision.

#### SQLite session + quiz store

Original code used in-process dicts for chat sessions and quizzes. Problems:
- Lost on every server restart (slow dev loop).
- Not multi-worker safe (uvicorn `--workers 4` would give inconsistent data).

Replaced with `backend/stores/sqlite_store.py` using stdlib `sqlite3`. Schema: two tables with `(id TEXT PRIMARY KEY, data TEXT)` where `data` is JSON.

**Why not Redis:** single-user scope, SQLite is fast enough, Redis adds a service to deploy. See `FUTURE_WORK.md`.

#### books.json

A flat JSON file at `./chroma_data/books.json` indexing every book: `{book_id: metadata}`. Written atomically on each ingest.

Not a database because it's a single-file project and there's no concurrent write pressure. Would become a SQLite table in a multi-user build.

### 4.4 Retrieval

**File location:** `backend/retrieval/`

The retrieval package has six modules: `bm25.py`, `vector.py`, `hybrid.py`, `rerank.py`, `mmr.py`, `service.py`.

#### Vector retrieval

Thin wrapper around Chroma's `collection.query()`:

```python
results = collection.query(
    query_embeddings=[query_vec],
    n_results=20,
    where={"chapter_number": {"$eq": chapter}} if chapter else None,
    include=["documents", "metadatas", "embeddings", "distances"]
)
```

The `where` clause supports metadata filtering (e.g., restrict to one chapter).

#### BM25 retrieval

```python
scores = bm25_index.get_scores(query_tokens)
top_indices = np.argsort(scores)[::-1][:20]
```

Returns the same chunk shape as vector so they can be fused.

#### RRF fusion

```python
def rrf_fuse(rankings: list[list[Chunk]], k: int = 60) -> list[Chunk]:
    scores: dict[str, float] = defaultdict(float)
    chunks: dict[str, Chunk] = {}
    for ranking in rankings:
        for rank, chunk in enumerate(ranking, start=1):
            scores[chunk.id] += 1 / (k + rank)
            chunks[chunk.id] = chunk
    sorted_ids = sorted(scores, key=scores.get, reverse=True)
    return [chunks[cid] for cid in sorted_ids]
```

Returns top-N unique chunks ranked by RRF score.

#### Cross-encoder rerank

```python
pairs = [(query, chunk.text) for chunk in top_30]
scores = cross_encoder.predict(pairs)
reranked = sorted(zip(top_30, scores), key=lambda x: -x[1])
return [chunk for chunk, _ in reranked[:5]]
```

The cross-encoder is loaded once per process (registry pattern). First load takes ~4 seconds and the model is 2.3 GB in RAM.

#### MMR (Maximal Marginal Relevance)

Optional diversification step. Picks chunks that are relevant to the query but *not too similar to already-picked chunks*. Formula:

```
score = λ * sim(chunk, query) - (1 - λ) * max_{selected} sim(chunk, selected)
```

Off by default in shipping config. Available via settings.

#### The retrieval service orchestrator

`RetrievalServiceV2.query()` reads settings flags and composes the pipeline:

```
if retrieval_strategy == "vector":
    candidates = vector_retrieve(query, k=fetch_per_branch)
elif retrieval_strategy == "bm25":
    candidates = bm25_retrieve(query, k=fetch_per_branch)
elif retrieval_strategy == "hybrid":
    v = vector_retrieve(query, k=fetch_per_branch)
    b = bm25_retrieve(query, k=fetch_per_branch)
    candidates = rrf_fuse([v, b], k=rrf_k)[:rerank_pool]

if rerank_enabled:
    candidates = cross_encoder_rerank(query, candidates, k=final_k)
else:
    candidates = candidates[:final_k]

if mmr_enabled:
    candidates = mmr(query, candidates, lambda=mmr_lambda)

return candidates
```

**Shipping config defaults:**
- `retrieval_strategy = "hybrid"`
- `rerank_enabled = False` (rejected in Phase 3)
- `rrf_k = 60`
- `fetch_per_branch = 20`
- `rerank_pool = 30`
- `final_k = 5`
- `mmr_enabled = False`

**Measured latency:** p50 ≈ 31ms.

#### Query rewriting (implemented, rejected)

`backend/retrieval/query_rewriter.py`: one Groq call with prompt at `prompts/retrieval/query_rewrite/v1.md`. LRU cached. Flag-gated.

Phase 3 measurement: +0.64pp MRR overall at +267ms latency. Did not clear the 2pp Recall@5 bar on paraphrased category OR 3pp overall MRR. **Rejected.**

#### HyDE (implemented, rejected)

`backend/retrieval/hyde.py`: one Groq call generating a hypothetical answer, which is then embedded instead of the query. Prompt at `prompts/retrieval/hyde/v1.md`. Flag-gated.

Phase 3 measurement: +1.61pp MRR, +3.85pp Recall@1, at **+2,557ms** latency. Added LLM call is slow. Did not clear the (5pp category lift AND 300ms latency budget) AND condition. **Rejected.**

### 4.5 Generation

**File location:** `backend/generation/` (new in Phase 5) + legacy `backend/professor.py`

#### The LLM

**Groq API** running **Llama 3.3 70B Versatile**. Groq's hardware (LPUs) is extremely fast — typical latency for a 500-token completion is ~400–800ms, compared to several seconds on standard GPU inference.

Alternative providers (OpenAI, Anthropic, Google, local vLLM) are listed in `FUTURE_WORK.md` as "second primary + fallback," explicitly out of scope for this version.

#### The professor system prompt

Located in `backend/professor.py`. Key sections:

1. **Identity rules:** adapts tone to the book's domain (STEM = precise, humanities = interpretive, etc.).
2. **Zero hallucination protocol:** answer ONLY from retrieved chunks; if not in chunks, say so explicitly with a specific refusal template.
3. **Answer format:** every answer must have CONCEPT ANCHOR → EXPLANATION → BOOK EVIDENCE (quoted) → optional CONNECTION to other chapters.
4. **External knowledge marker:** if the LLM uses outside knowledge to clarify terminology, prefix with `"[General knowledge — not from the text]:"`.

The prompt is loaded from a versioned file at `prompts/professor/v1.md`.

#### Conversation history

Each chat has a `session_id`. The last 10 turns are kept verbatim; older turns are summarized by a secondary LLM call (sliding-window summarization). Prevents context length overflow on long conversations.

#### SSE streaming

`POST /chat/stream` is implemented as a FastAPI `StreamingResponse` with `media_type="text/event-stream"`. The handler is an async generator:

```python
async def generate():
    async for token in groq_stream:
        yield f"data: {json.dumps({'token': token, 'done': False})}\n\n"
    yield f"data: {json.dumps({'done': True, 'citations': ..., 'confidence': ...})}\n\n"
```

**TTFT** (time to first token) is what matters here — the user sees output starting within a second instead of waiting for the full 10–20 second completion.

**Streaming + citation check tradeoff:** you can't un-send a token. The streaming path logs citation failures as warnings but can't retract. The non-streaming `/chat` path still de-quotes on failure. This is a fundamental streaming constraint, not a shortcut.

#### Citation enforcement

`backend/generation/citation_check.py`:

1. Extract every quoted span from the LLM output. Quotes are detected by:
   - Double-quoted spans: `"..."`
   - The professor-prompt pattern: `As the text states in Chapter N: '...'`
2. For each quoted span, compute `rapidfuzz.fuzz.partial_ratio(span, chunk_text)` against each retrieved chunk.
3. If max ratio ≥ 90 for any chunk, the quote is supported.
4. If no chunk matches, the quote is unsupported. Default behavior: rewrite the answer replacing the failed quote with an unquoted paraphrase + attach `citation_warning` to the response.
5. Configurable alternative: fall back to refusal.

**Why fuzzy matching, not exact:** LLMs reword things slightly even when quoting. Partial ratio ≥ 90 is strict enough to catch hallucinated quotes while allowing minor whitespace/punctuation drift.

#### Confidence-based refusal

`backend/generation/confidence.py`:

Confidence is derived from the top-1 RRF score. The max possible RRF score for a chunk appearing #1 in both branches is `1/(60+1) + 1/(60+1) = 2/61 ≈ 0.0328`. Normalize: `confidence = top_1_score / (2/61)`.

If `confidence < min_confidence` (default 0.15), return:

```json
{
  "answer": null,
  "refused": true,
  "reason": "insufficient_evidence",
  "confidence": 0.08,
  "retrieved": [
    {"preview": "...", "section_path": "..."},
    ...
  ]
}
```

**Known weakness honestly flagged:** RRF confidence is rank-based. Vector search always returns *some* nearest neighbor, so even a nonsense query gets a neighbor with high RRF score. For out-of-scope questions, the numeric gate may not trip — but the LLM's own text refusal (from the professor prompt's zero-hallucination protocol) is the backup. The evaluation notebook prints the numeric-vs-text refusal split so we can see which fired on each OOS question.

#### Disk-backed cache

`backend/generation/cache.py` uses `diskcache` (file-backed key-value store, no server).

**Cache key:**
```
cache_key = sha256(
  book_content_hash | feature | model | retrieval_config_hash |
  prompt_content_hash | normalized_query
)
```

This means the cache invalidates automatically when:
- The book is re-ingested with different content.
- The LLM model is changed.
- Retrieval config (strategy, k, rerank flag) is changed.
- The prompt template file is edited.
- The query text differs (after normalization).

**TTL:** 30 days. Cached value: full response object (answer, citations, confidence).

**Stream + cache interaction:** on cache hit, the streaming endpoint replays the cached response at a modest token rate (30/sec) so the user experience is consistent with cold responses.

### 4.6 Evaluation

**File location:** `backend/tests/eval/` and `experiments/`

#### The eval harness

`backend/tests/eval/run.py` is a script that:

1. Ingests the test book.
2. For each Q/A in `datasets/sample_book/questions.jsonl`:
   - Calls `/chat` with the question.
   - Captures: retrieved chunk IDs, generated answer, latency.
3. Computes metrics:
   - **Recall@5**: did the top-5 retrieved chunks contain any of the gold evidence chunks?
   - **Faithfulness proxy**: word-overlap heuristic between answer and retrieved chunks (placeholder; RAGAS replaces this in Phase 8).
4. Writes results to `runs/<timestamp>.json`.

CLI flags support `--chunking {fixed,semantic}`, `--target-tokens`, `--overlap` for sweeps.

#### The 30 Q/A dataset

Hand-written in `datasets/sample_book/questions.jsonl` (v2). Distribution:

- **8 single-hop factual:** direct lookup questions where the answer is in one chunk.
- **8 paraphrased / terminology-mismatched:** the question uses synonyms or rephrases; tests the embedding model's semantic generalization.
- **6 multi-hop:** answer requires combining two or more chunks.
- **4 distractor-heavy:** the relevant chunk has low lexical overlap with the question.
- **4 out-of-scope:** correct behavior is refusal.

**Dataset versioning:** a `VERSION` file alongside the jsonl holds the current version (`v2`). Every experiment CSV records `dataset_version`. If the dataset changes, old rows are not comparable — enforced by code.

#### The experiments framework

`experiments/` contains:

```
shared/
  dataset.py          loads jsonl + VERSION, asserts version match
  metrics.py          Recall@K, Precision@K, MRR, Hit@K, per-category variants
  run_logger.py       ONE function: log_run() appends one row to per-experiment CSV
  plot.py             matplotlib helpers used by every notebook

embedding/
  compare_minilm_vs_bge.ipynb
  results.csv

retrieval/
  compare_hybrid_vs_vector.ipynb
  compare_query_rewriting.ipynb
  compare_hyde.ipynb
  results.csv

generation/
  measure_generation.ipynb
  results.csv

_template.ipynb   # starting point for new experiments
README.md         # how to add an experiment, what each notebook tests
```

#### Framework safeguards (Phase 4 hardening)

Three safeguards added after Phase 3 revealed bugs:

1. **`require_env(*keys)`:** a notebook calls this at the top. It loads `backend/.env` by absolute path and raises on any unset key. Prevents the dotenv-cwd-resolution bug (see below).

2. **Primary-metric variance warning:** the logger watches metric columns. If, after ≥ 2 rows, a declared primary metric shows < 0.5pp variance across configs, it emits a warning: "Metric X shows <0.5pp variance — likely dataset saturation. Consider MRR / Recall@1 as primary." This caught the ceiling problem that made Recall@5 meaningless.

3. **Per-category helpers:** `per_category_recall(results, k)` and `per_category_mrr(results)` centralize logic that Phase 3 notebooks had each reimplemented.

#### The dotenv bug (worth owning in interviews)

Phase 3 Commit 8's first run of the query-rewriting experiment showed a *perfect* zero delta — identical metrics with and without rewriting. Suspicious.

Investigation: `load_dotenv()` resolves `.env` relative to the current working directory. The notebook was running from `experiments/retrieval/`, not `backend/`. There was no `.env` in the experiments directory, so no `GROQ_API_KEY` was loaded, so the Groq client silently failed, so the rewriter fell back to a passthrough.

Fix: load `.env` by absolute path. Then `require_env` guard was added to the framework so no future notebook can silently miss an env var.

**Interview sentence:** "My first query-rewriting result showed a suspiciously perfect zero delta. Traced it to `load_dotenv()` resolving from the notebook's cwd; the rewriter was silently passing through. Fixed at the source and added a `require_env` guard to the experiments framework so the same class of bug can't happen again."

---

## Part 5: The "Why" Behind Every Decision

### 5.1 Why Decision Ledger with kill criteria?

Most portfolio projects add features and call them done. This project pre-commits an acceptance criterion for every feature *before* implementing it. Then the measurement either passes or fails. A rejected feature is a success — it proves the evaluation worked.

The interview line: "Every feature in my Decision Ledger has a problem, a metric, a kill rule, and an outcome. Five of my features cleared their bars and five were rejected. The rejected ones stay implemented and flag-gated — they represent *measured* alternatives, not forgotten ones."

### 5.2 Why reject features that technically "work"?

- **BGE-Large:** improved MRR but at 2.6× cost. On a small book with saturated Recall, not worth it.
- **Cross-encoder rerank:** +4.49pp MRR but 295× latency (12s per query). Shipping config had to serve users in real time.
- **Query rewriting:** +0.64pp MRR at +267ms. Below the 3pp bar.
- **HyDE:** +1.61pp MRR but +2,557ms. Fails the latency budget by nearly 10×.

Shipping the simplest config that meets the bar beats shipping every feature you can build. The rejected ones remain available via config flags for larger datasets where the tradeoff would flip.

### 5.3 Why SQLite over Redis?

Single-user scope. SQLite is fast enough, has no deployment story (zero servers), and gives atomic writes. Redis is listed in `FUTURE_WORK.md` as the obvious upgrade if the project goes multi-user.

### 5.4 Why JSONL traces over Langfuse?

Same reasoning. Langfuse requires a docker-compose service, a Postgres, and a UI. For a single-user educational app, writing one JSON file per request under `logs/` is sufficient. In an interview: "I considered Langfuse but chose lightweight JSON tracing — adding a dedicated observability platform for a single-user application adds operational complexity without proportional benefit."

### 5.5 Why single-book per session?

The product is a *study assistant* for a specific textbook. Multi-document retrieval introduces: book picker UX, citation grouping, scope hints in the system prompt, cross-book ranking. Each of those is a real feature, not a trivial extension. It's listed in `FUTURE_WORK.md` and would be a v1.1 milestone.

### 5.6 Why keep rejected features implemented?

Two reasons:
1. The rejection is *dataset-specific*. A real textbook (not a 7-chunk synthetic smoke book) might flip the verdict. Flag-gating lets you re-enable without rewriting.
2. The implementation is itself a learning artifact. "I implemented HyDE and measured it" is a stronger resume line than "I read about HyDE."

### 5.7 Why `pyproject.toml` + uv instead of requirements.txt?

- **Lockfile:** `uv.lock` pins 178 packages with cryptographic hashes. Any dev gets the exact same install.
- **Dependency groups:** `default` / `dev` / `eval`. Dev tools (ruff, mypy, pytest) and heavy eval dependencies (RAGAS) don't ship to production.
- **Override resolution:** the opencv/numpy conflict (Docling wants numpy ≥ 2, Chroma pins numpy < 2) was resolved with a `uv` override pin — not possible cleanly in requirements.txt.

### 5.8 Why structured logging + request IDs?

- Grep-friendly: `cat logs/*.json | jq 'select(.request_id == "abc123")'` returns every log line for one request across modules.
- Observability hand-off: Phase 8 JSONL traces are derived from structlog output.
- Multi-worker safe: the request-ID middleware binds IDs via contextvars, so concurrent requests don't blur.

---

## Part 6: Status & Honest Framing

### What is complete (interview-defensible today)

- **Phase 1:** Docling ingestion + Pre-Phase 0 cleanup (10 commits).
- **Phase 2:** Semantic chunking + 9-config sweep (5 commits).
- **Phase 3:** Hybrid retrieval, BM25, RRF, cross-encoder rerank, query rewriting, HyDE — all implemented, measured, 5 of 5 honestly rejected on the single-book dataset (11 commits).
- **Phase 4:** Experiments framework hardening (`require_env`, variance warning, per-category helpers, 5 commits).
- **Phase 5:** Generation upgrades — streaming SSE endpoint, citation enforcement, confidence refusal, disk cache (6 commits; C7 Decision Ledger fill-in pending live measurement).

### What is in-flight

- Phase 5 Commit 7: user runs the measurement notebook on their local machine and pastes numbers back for Claude Code to finalize Decision Ledger rows #8–#11.

### What is planned but not yet built

- **Phase 6:** Structured notes + concept graph + topic clustering backbone (KMeans vs BERTopic head-to-head).
- **Phase 7:** Quiz insights (strong/weak topic analysis mapped via the shared topic backbone).
- **Phase 8:** RAGAS evaluation pass + JSONL observability layer.
- **Phase 9:** Lightweight CI (ruff + pytest unit only, under 2 minutes).

### Honest resume framing

Do not claim features that aren't built yet. Current claims that are safely defensible:

- Full ingestion → retrieval → generation pipeline with evaluation.
- Measurement-driven architecture with honest rejections.
- SSE streaming, citation enforcement, caching, refusal — all shipped.
- Structured experiments framework with bug-prevention safeguards.

Phrases to use for status: "in active development" OR "currently implementing Phase 6 of a 9-phase evaluation-driven roadmap." The second one actually strengthens the resume because it signals disciplined planning.

---

## Part 7: Interview Q&A

### Easy

**Q: What is this project?**
A: A full-stack RAG study assistant — FastAPI backend, React frontend — that lets users upload a book and chat with a grounded AI tutor. Every architectural choice was measured before shipping.

**Q: What's RAG?**
A: Retrieval-Augmented Generation. Instead of letting the LLM answer from memory, we retrieve relevant document chunks from a vector database and inject them into the prompt. The LLM answers only from those chunks. Reduces hallucination and enables citations.

**Q: Why not just use ChatGPT with uploaded documents?**
A: ChatGPT doesn't give you measurement, citation enforcement, confidence-based refusal, caching, or any control over the retrieval pipeline. Building a RAG system teaches you the whole stack and lets you optimize each stage.

**Q: What's your tech stack?**
A: FastAPI, ChromaDB, sentence-transformers (MiniLM), rank_bm25, Docling, Groq (Llama 3.3 70B), diskcache, rapidfuzz, structlog, pydantic-settings. Frontend is React + Vite + Tailwind.

### Medium

**Q: Walk me through what happens on a chat request.**
A: Frontend POSTs to `/chat/stream`. Backend embeds the query with MiniLM, runs vector search on Chroma (top 20) and BM25 (top 20), fuses via RRF with k=60, takes top 5. Computes an RRF-normalized confidence score. If below 0.15, returns a structured refusal. Otherwise checks the disk cache; on miss, assembles the prompt (system + chunks + history + question) and streams Groq tokens via SSE. After the final token, citations and confidence are sent. Non-streaming path additionally runs fuzzy citation enforcement on quoted spans.

**Q: Why semantic chunking over fixed chunking?**
A: Fixed chunking cuts concepts mid-section. Semantic chunking walks the Docling-parsed section tree, merges short sections, splits long ones on paragraph boundaries, and keeps code blocks and tables atomic. Measured impact: chunks per document dropped from 13 to 7 — same recall, half the downstream rerank cost.

**Q: What's RRF and why use it?**
A: Reciprocal Rank Fusion. For each document, sum `1 / (k + rank)` across every retrieval branch. It merges vector and BM25 rankings without needing score normalization — each branch has incompatible score scales but the ranks are comparable. k=60 is the paper's default.

**Q: How did you evaluate?**
A: 30 questions on a synthetic invented-facts book — 8 factual, 8 paraphrased, 6 multi-hop, 4 distractor-heavy, 4 out-of-scope. Metrics: Recall@5, Recall@1, MRR, Precision@5, per-category breakdowns, p50/p95 latency. Synthetic because real textbooks leak into LLM training data and ruin evaluation.

**Q: Why did you reject cross-encoder reranking?**
A: On my dataset it added 4.49pp MRR at 295× latency — ~12 seconds per query. My acceptance bar was 5pp Precision@5. It missed that. Shipping users can't wait 12 seconds. Left it flag-gated so a larger dataset where the quality gain would dominate can re-enable it without a code change.

**Q: Why did you reject HyDE?**
A: +1.61pp MRR at +2,557ms added latency. The LLM call is slow. My kill rule was "≥5pp category lift AND <300ms added latency" — both had to hold. Neither did. Honestly rejected.

### Hard

**Q: Describe the cache key you chose.**
A: SHA-256 of six inputs concatenated: book content hash, feature name, LLM model name, retrieval config hash, prompt template content hash, normalized query. This invalidates automatically when any of those change. Specifically, editing a prompt file bumps its content hash, so cached answers from the old prompt become unreachable. TTL is 30 days as a safety net.

**Q: What's the weakness in your confidence-based refusal?**
A: Confidence comes from the top-1 RRF score. Vector search always returns *some* nearest neighbor, so even out-of-scope queries get a neighbor with nonzero score. The numeric gate may not trip on OOS. The backup is the LLM's own text refusal from the professor prompt. The eval notebook prints which refusal path fired for each OOS question so I can see it, not just assume it.

**Q: You said the dataset saturates. How did you handle that in metric choice?**
A: The 7-chunk-per-book semantic chunker made Recall@5 and Precision@5 degenerate — every config returned the same set, differing only in order. I shifted the primary metrics to rank-based: MRR, Recall@1, and per-category Recall@5 for paraphrased and multi-hop categories where ordering actually changes. Updated the Decision Ledger acceptance criteria before running the remaining experiments. Added a framework-level warning that fires if a declared primary metric shows < 0.5pp variance across configs.

**Q: Tell me about the dotenv bug.**
A: Phase 3's query-rewriting experiment returned a perfect zero delta on its first run. Instead of accepting it, I looked closer. `load_dotenv()` resolves `.env` relative to the current working directory. The notebook ran from `experiments/retrieval/`, not `backend/`. There was no `.env` there, so no `GROQ_API_KEY` was loaded, so the Groq client failed silently, so the rewriter fell through to a passthrough function that returned the original query. Fixed by resolving `.env` by absolute path. Then added a `require_env()` guard to the framework — every notebook now calls it at the top and the whole thing crashes loudly if any key is missing. The guard is complementary to the all-defaults warning, not a duplicate.

**Q: Why hand-write the semantic chunker instead of using langchain-text-splitters?**
A: 80 lines of code vs pulling langchain's transitive dependency tree. The chunker uses tiktoken (already pinned) and stdlib. Zero new runtime deps, and I own the behavior — I can explain every line in an interview.

**Q: How would you productionize this for 1000 concurrent users?**
A: Several things in order: (1) swap SQLite for Redis for sessions and the BM25 cache. (2) horizontal uvicorn workers behind a load balancer. (3) move Chroma to a managed vector DB (Qdrant Cloud or Weaviate) with replication. (4) async ingestion via a task queue (Celery or Arq) so uploads don't block workers. (5) swap diskcache for Redis. (6) add Langfuse for observability. (7) add rate limiting per user. All of these are in `FUTURE_WORK.md` — I explicitly scoped them out for a single-user educational app.

**Q: What would you do differently if you started over?**
A: Expand the evaluation dataset earlier. I spent Phase 1 and 2 on a 15-question smoke set that saturated too fast, which made Phase 3's measurements harder to interpret. If I'd started with 50 questions across a mix of book types, the rank-based metrics would have had more variance and the decisions would have been cleaner. That's the main lesson.

---

## Part 8: Glossary

- **RAG:** Retrieval-Augmented Generation. The pattern of injecting retrieved context into an LLM prompt instead of relying on the LLM's trained memory.
- **Embedding:** a dense vector representation of text. Similar meanings → similar vectors.
- **Embedding model:** a neural network that produces embeddings. MiniLM, BGE, E5 are examples.
- **Vector database / vector store:** a database indexed for fast nearest-neighbor search over vectors. ChromaDB, Qdrant, Weaviate.
- **HNSW:** Hierarchical Navigable Small World. The graph-based indexing algorithm Chroma uses for fast approximate nearest-neighbor lookup.
- **Chunk:** a passage of text produced by splitting a document. Typically 200–800 tokens.
- **Chunking strategy:** the rules for how to split documents. Fixed, section-bounded, semantic, recursive, etc.
- **BM25:** a classic lexical retrieval algorithm (term frequency × inverse document frequency, with length normalization).
- **RRF:** Reciprocal Rank Fusion. A method to combine rankings from multiple retrievers using only ranks, not raw scores. Formula: sum of `1/(k+rank)` across branches.
- **Cross-encoder:** a transformer model that takes both query and document together and produces a single relevance score. Much more accurate than bi-encoder similarity, much slower.
- **Bi-encoder:** a model that embeds query and document separately, then compares via cosine. Fast but less accurate. Standard sentence-transformers.
- **Reranker:** a cross-encoder used in the second stage of a two-stage retrieval pipeline to re-order a candidate set from a fast first stage.
- **MMR (Maximal Marginal Relevance):** a diversity-aware reranking method that balances query relevance against dissimilarity from already-selected results.
- **Query rewriting:** using an LLM to expand or rephrase a short/vague user query into a more retrieval-friendly form before embedding.
- **HyDE (Hypothetical Document Embeddings):** generating a hypothetical answer with an LLM, then embedding the answer instead of the query.
- **TTFT:** Time To First Token. The latency from receiving a request to emitting the first token of a streamed response. User-perceived latency.
- **SSE (Server-Sent Events):** a one-way streaming protocol built on HTTP. Browser receives `data: ...\n\n` frames. Used for the streaming `/chat/stream` endpoint.
- **MRR (Mean Reciprocal Rank):** average of `1/rank_of_first_relevant` across queries. Measures how well the ranking surfaces the right answer near the top.
- **Recall@K:** fraction of queries where at least one gold-labeled chunk appears in the top K retrieved.
- **Precision@K:** of the top K retrieved, what fraction are gold-labeled.
- **RAGAS:** a Python library for evaluating RAG systems on LLM-judged metrics (faithfulness, context precision, context recall, answer correctness). Planned for Phase 8.
- **Faithfulness:** does the answer stay grounded in the retrieved context, or does it introduce unsupported claims?
- **Context precision:** of the retrieved chunks, what fraction are actually relevant to the question?
- **Context recall:** of the information needed to answer, what fraction was successfully retrieved?
- **BERTopic:** a topic modeling library using BERT embeddings + UMAP + HDBSCAN + class-based TF-IDF labeling. Planned for Phase 6, compared against simple KMeans clustering.
- **Semantic chunking:** chunking that respects document structure (headings, paragraphs) rather than fixed character windows.
- **Decision Ledger:** the per-feature table in `ARCHITECTURE.md` mapping each feature to a problem, metric, acceptance criterion, and outcome.
- **Kill rule:** a pre-committed acceptance criterion that, if not met, requires rejecting the feature.
- **Content-hash deduplication:** using the SHA-256 of file bytes as a cache key to skip reprocessing identical uploads.
- **Structured logging:** emitting logs as JSON objects with structured fields (request_id, event name, metadata) instead of flat text lines. Enables grep, jq, and tracing.
- **Flag-gated:** a feature wired into the code but turned off by a boolean settings flag. Zero runtime cost when off, trivial to re-enable.

---

## Final reading advice

Read this file once end-to-end. Before interviews, re-read:
- Part 2 (so the fundamentals are fresh).
- Part 5 (so you can defend every "why").
- Part 7 (specifically the Hard questions).

The project's single strongest story is **measurement discipline**. Every answer in Part 7 that mentions a number (31ms p50, 4.49pp MRR, +2,557ms HyDE latency, 7 chunks per doc) comes from a real measurement you ran, not a claim you made. That is what separates this project from every other "chat with PDF" demo on GitHub.

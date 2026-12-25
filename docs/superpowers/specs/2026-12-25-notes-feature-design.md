# Notes feature — design

_Date: 2026-12-25 · Status: proposed (awaiting approval) · Branch target: a new `notes` feature branch off `main`_

## Intent & why

Turn the project (working name **grasp**) from a RAG-only app into a **study assistant**. The first study feature is **Notes**: a synthesized, comprehensive study document generated from an uploaded book, in the style of turbo.ai notes the user studies from.

Notes is a **different job from the RAG chat**:

- **Chat (RAG):** fetches the _exact words_, cites them, refuses when it's not in the text. Precision tool. (Already built.)
- **Notes:** comprehensive **synthesis** — cover _every_ topic, reorganize the material into clean, studyable structure, reworded (not verbatim). Faithful to the source but **not** citation-chipped.

Who it's for: a student revising from their own uploaded material instead of re-reading the book.

## Goals

- Generate a clean, structured study note for a whole book: a title, a one-line hook, themed sections (bold key terms, bullets, verbatim code/tables where present), and a **Key Terms glossary**.
- **Comprehensive:** no topic dropped. (This is the defining property.)
- **Reworded**, clean note-language — not the book's exact sentences.
- **Faithful:** no invented facts; synthesis stays grounded in the source content.
- Cache generated notes so a repeat view is instant; persist across reloads.
- Render in a dedicated **Notes** view, reusing the existing Markdown renderer.
- Produce structure (per-chapter sections + extracted key terms) that **flashcards and mindmap can reuse later**.

## Non-goals

- **Not** retrieval-based. Notes must NOT go through the top-k retriever (that drops content by design). It reads the **entire** content.
- **No inline citation chips / verbatim-quote enforcement** (that's the chat's job).
- **Not** multi-file "course pack" notes yet — one book = one collection stands. Multi-file ingestion is a later track.
- **Not** the dark/gamified re-skin, rename, or two-surface restructure — separate follow-on track. Notes lands functionally in the current frontend first.
- **Not** the multi-provider model/settings layer (choose Groq/OpenRouter/OpenAI/Anthropic/Gemini + model + API key, free default) — its own track, **right after Notes**. See "LLM call routing" below: Notes is built so that layer drops in with no rewrite.

## Anti-goals (failure even if it "works")

- A note that silently omits chapters/topics (defeats the whole purpose).
- A note that reads like a retrieval answer ("the text does not cover…") or like cited chat.
- A note so long/rigid it's not actually studyable; or one that fabricates to sound complete.

## Constraints

- Groq free tier, model `openai/gpt-oss-120b` (reasoning model). Per-call token budget is real → favor many small focused calls over one huge prompt.
- Reuse existing infra: `retriever.get_chapter_chunks(book_id, chapter)` (returns **all** chunks for a chapter, not a query), the Groq client pattern from `quiz_engine.py`, the generation cache (`backend/generation/cache.py`), the SQLite store (`backend/stores/sqlite_store.py`), structlog logging (UTF-8 safe), and the frontend Markdown renderer (`react-markdown` + `remark-gfm`, already in `ChatPanel.jsx`).
- Windows/UTF-8 logging fix already in place.

## Approaches (considered)

1. **Stuff-it-all-in-one-prompt.** Concatenate every chunk → one call → full notes. Simple, but overflows context on real books and quality degrades with prompt size. _Rejected: doesn't scale, risks dropping content._
2. **Map-reduce. ✅ chosen.** _Map:_ generate a structured note section per chapter from that chapter's full chunks. _Reduce:_ a second pass writes the hook + cross-cutting Key Terms glossary and lightly binds the sections. Guarantees coverage, scales to any size, each call focused (higher quality), and the per-chapter sections become the substrate for flashcards/mindmap. _Chosen._
3. **Outline-first.** One pass plans topic-themes across the whole book, then fills each theme by pulling relevant chunks. Closest to topic-organized (not chapter-organized) headers, but re-introduces retrieval per theme → risks dropping topics; most complex. _Rejected: fights the "no topic left out" goal._

## The design (decided)

### Data flow (backend)

1. **Enumerate chapters** from book meta (`book["chapters"]`).
2. **Map (per chapter):** `get_chapter_chunks(book_id, n)` → _all_ chunks for chapter `n` → one Groq call → a clean Markdown section for that chapter (heading, bulleted synthesis with bold key terms, verbatim code/tables preserved, reworded prose). Prompt forbids "not in the text" phrasing and verbatim copying; instructs faithful rewording and full coverage of the chunks given.
3. **Reduce (whole book):** one Groq call over the chapter sections (or their headings + key points) → a one-line **hook** intro + a de-duplicated **Key Terms glossary** `[{term, definition}]`, plus light cross-section binding (ordering, a short overview line). Does not rewrite the sections.
4. **Assemble & persist:** a notes envelope:
   ```json
   {
     "book_id": "...",
     "title": "...",
     "hook": "...",
     "sections": [{"chapter": 2, "heading": "...", "markdown": "..."}],
     "key_terms": [{"term": "Drift", "definition": "..."}],
     "source_chapters": [1,2,3,4],
     "generated_at": "..."
   }
   ```
   Markdown carries the prose (reuses the renderer); `sections` + `key_terms` are structured for flashcards/mindmap reuse.
5. **Cache & store:** write-through the generation cache (keyed by book content hash + feature `notes` + model + prompt hash) and persist the envelope in the SQLite store so a repeat view is instant and survives reload.

### API

- `POST /notes/generate` `{book_id}` → generates (or returns cached) the notes envelope. Long-running; returns the whole envelope when done. (Streaming per-section is a possible enhancement, not required for v1.)
- `GET /notes/{book_id}` → returns the stored envelope if present, else 404 (frontend then offers "Generate notes").

### Frontend

- A new **Notes** view/tab. On open: `GET /notes/{book_id}`; if none, a "Generate notes" button calls `POST /notes/generate` (with a progress/loading state, since it's many LLM calls). Render `title` + `hook` + each section's Markdown (existing `Prose`/`react-markdown` component) + a Key Terms list + a quiet "synthesized from chapters X–Y · reworded, not quoted" footer.
- Scope: whole-book by default. (Per-chapter notes is a trivial later addition since the map step is already per-chapter.)

### LLM call routing (choke-point for the future provider layer)

`NotesEngine` makes all its model calls through **one** small helper (e.g. `llm_complete(messages, *, temperature, max_tokens)`), not the raw Groq client directly. For v1 that helper wraps the existing Groq client + `settings.groq_model` (default `openai/gpt-oss-120b`, a free, strong reasoning model — adequate because RAG fetches exact words and Notes concepts are universal). The next track swaps that single helper for a provider-abstraction (Groq/OpenRouter/OpenAI/Anthropic/Gemini, model + key from settings, free default chosen after a live check of current free tiers) — so Notes, chat, and quiz all switch at once with no change to feature code. v1 does **not** build the abstraction or settings UI; it only confines the call site.

### Grounding without chips

Faithfulness is enforced by **prompt** (cover only what's in the provided chunks; reword, don't invent) — not by the chat's quote-verification machinery. No citation chips. A light optional guard (e.g., flag a section whose content has near-zero overlap with its source chunks) is a possible later addition, not v1.

## What's left to the builder

- Exact prompt wording for map and reduce (tone, Markdown conventions, "no topic left out", "reword don't quote", keep code/tables verbatim).
- Per-map chunk budget / truncation strategy for very large chapters (e.g., sub-split a huge chapter across calls, then merge).
- Whether to store per-chapter notes individually (enables per-chapter regen) or only the whole-book envelope. _Builder's call; recommend whole-book envelope for v1, per-chapter keys if cheap._
- Cache key helper reuse (`generation.cache.build_request_key`) vs a notes-specific key.
- Loading UX for the multi-call generation (simple spinner + "generating N sections" is fine for v1).
- Test coverage: a `NotesEngine` unit test with a mocked Groq client (map produces a section, reduce produces hook+glossary, assembly shape), mirroring `test_professor_stream.py` / quiz tests.

## Rollout

New `notes` branch off `main`. Build backend `NotesEngine` + endpoints + tests, then the frontend Notes view. Commit in small steps. Re-skin/rename/two-surface is the next track after Notes works.

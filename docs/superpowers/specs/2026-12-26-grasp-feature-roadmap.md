# grasp — Feature Roadmap (design-for-all)

One design overview for the whole batch the user asked for, so we can build them **one by one** with a focused plan each. Each section is a mini design: intent, approach against the current architecture, non-goals, size, and dependencies. The build order and rationale are at the bottom.

## Architecture we're building on

- **Backend:** FastAPI (flat modules, cwd=backend). One Chroma collection per book. SQLite store (`notes`, `quiz`, chat sessions…). All LLM calls go through `generation/llm.complete()`. Ingestion via **Docling** (`IngestionServiceV2`) → semantic chunks → MiniLM embeddings. Hybrid retrieval (BM25 + vector + RRF), reranker available (off by default).
- **Frontend:** grasp two-surface shell — `Landing` (RAG front door) / `Hub` (gamified study hub), switched by `state.surface`; localStorage; panels (Chat, Notes, Quiz, Evaluation) + `src/lib/progress.js` (mastery/XP).
- **Pattern for a per-book study feature** (proven by Notes): `<feature>_engine.py` using `complete()` → persist in a SQLite table → `POST /<feature>/generate` + `GET /<feature>/{book_id}` → a `<Feature>Panel.jsx` + a Hub tab.

---

## 1. Multi-format upload (PPTX / DOCX / PDF / TXT)

**Intent:** accept the formats students actually have (slides, docs), not just PDF/DOCX/TXT.

**Approach:** Docling already parses PDF, DOCX, **PPTX**, HTML, MD, images; TXT is a trivial direct read. Extend the frontend `accept` list and the backend extension/MIME handling in `IngestionServiceV2`; confirm the PPTX path end-to-end. Legacy binary `.doc`/`.ppt` are **out of scope** (Docling targets the modern XML formats) — surface a clear "convert to .docx/.pptx" message rather than failing silently.

**Non-goals:** OCR tuning, audio/video, legacy `.doc`/`.ppt`.

**Size:** Small (ingestion extension + accept list + a format-validation message). **Deps:** none.

## 2. Library (shelf of your sources)

**Intent:** see every uploaded source and pick/switch/delete, instead of only the one just uploaded.

**Approach:** `GET /books` already returns all books. Add a **Library** on the Landing: a grid of source cards (title, author, domain, chapter count) → clicking loads it into `state.book`; upload stays available. Add `DELETE /book/{id}` (remove collection + rows) for housekeeping. The Landing becomes: wordmark + hero + (library grid | upload) ; the Hub's "← front door" returns here to switch sources.

**Non-goals:** multi-user accounts, sharing, cloud sync (all local/single-user for now).

**Size:** Small–medium (mostly frontend; one delete endpoint). **Deps:** pairs naturally with #1.

## 3. Flashcards

**Intent:** generate flip-card decks to review from.

**Approach:** mirror Notes. `flashcards_engine.py` with `complete()` generates `[{front, back, chapter}]` from chapter chunks (map per chapter, cap count); persist in a `flashcards` SQLite table; `POST /flashcards/generate` (+ `force`), `GET /flashcards/{book_id}`. Frontend `FlashcardsPanel.jsx`: a deck with flip + next/prev + "known/again" self-grading; new Hub tab. **Gamification tie-in:** reviewing a deck can award XP; "known" ratio can feed a chapter's mastery alongside quizzes.

**Non-goals:** spaced-repetition scheduling (SM-2) in v1 — just a reviewable deck; SRS can come later.

**Size:** Medium (closely mirrors Notes). **Deps:** none beyond the existing per-book pattern.

## 4. Mindmap (on-demand concept map)

**Intent:** when the user asks, show how the concepts in a source connect.

**Approach:** `mindmap_engine.py` → `complete()` returns a graph `{ nodes:[{id,label,chapter?}], edges:[{from,to,label?}] }` synthesized from the book (concepts + relationships, deduplicated); persist as JSON (`mindmap` table); `POST /mindmap/generate` (+ `force`), `GET /mindmap/{book_id}`. Frontend `MindmapPanel.jsx` renders the graph on a **Generate** click (on-demand, as requested). Visualization: start with a dependency-light radial/force SVG (hand-rolled or a small lib) themed to grasp; keep nodes clickable to scope chat to that concept/chapter.

**Non-goals:** freeform manual editing of the map; huge (100+ node) layouts in v1.

**Size:** Medium–big (graph-generation reliability + a legible layout). **Deps:** none beyond existing; benefits from the Notes synthesis approach.

## 5. Folders / course-packs (study across many files)

**Intent (the turbo.ai use case):** group several files on one subject into a folder and **study + make notes from all of them together**.

**Approach (needs its own full design + plan — this is the big one):** a `folders` entity (id, name, member `book_id`s) in SQLite + CRUD endpoints. Cross-source study = **multi-collection retrieval**: query each member book's Chroma collection and RRF-merge the results (reuses the existing hybrid retriever per collection; no re-embedding) — preferred over rebuilding one combined collection (which duplicates storage and re-ingest). Each engine (chat, **notes**, quiz, flashcards, mindmap) gains a "source = folder" path that fans out over members and synthesizes across them; **folder-level notes** (one study doc from all materials) is the headline. Frontend: Library gains folder create + add/remove members; Hub can target a folder as its "source", with chapters replaced by a per-file / per-topic breakdown.

**Non-goals:** cross-folder search; automatic topic clustering of files (manual grouping first).

**Size:** **Big** — data model + retrieval + every engine touched + UI. **Deps:** Library (#2) for membership UI, and best **after** the per-source engines (Notes done; Flashcards #3; Mindmap #4) exist so the folder versions extend them rather than being built twice.

## 6. Multi-provider model/settings layer (already queued, parallel track)

Swap source + model + API key across Groq / OpenRouter / Claude / ChatGPT / Gemini from a Settings page; free default stays. Independent of the above — the `complete()` choke-point is already the single integration point. Can slot in any time; lands best inside the new Settings surface.

---

## Build order & rationale

1. **Multi-format + Library** — foundational, small, and it's what makes "many files" real. Do together.
2. **Flashcards** — self-contained quick win; mirrors Notes.
3. **Mindmap** — on-demand concept graph.
4. **Folders / course-packs** — the heavy one; build last, on top of 1–3, with its own design doc + plan.
5. **Multi-provider settings** — independent; slot in whenever (pairs well with a Settings surface).

Each feature gets its own `docs/superpowers/specs/<date>-<feature>-design.md` + `plans/<date>-<feature>.md` and is built TDD, one at a time. This file is the map; the per-feature docs are the detail.

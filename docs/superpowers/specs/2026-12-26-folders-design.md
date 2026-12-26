# Feature #4 — Folders / course-packs (design)

The big one, off the [grasp roadmap](2026-12-26-grasp-feature-roadmap.md). Branch `grasp-folders`, off `phase5-generation`. Dark theme only.

## Intent / why

The user's core turbo.ai use case: *"if I have a lot of ppts/pdfs on a particular subject and I need all of them together to make one notes or study from it, I can make a folder and study from all of them together."* Today one upload = one source = one collection, and every feature works on a single source. Folders let a student group several sources and **ask across all of them** and **make one study doc from all of them**.

## Goals (v1)

- **Create folders**, name them, and **add / remove sources** (membership). A source can be in more than one folder.
- **Folder chat** — ask a question and get a cited answer drawn from **every** source in the folder (citations name which source each quote came from).
- **Folder notes** — generate **one** synthesized study document from all the folder's sources (organized by source, with a folder-level intro and a merged glossary).
- Folders show up in the **Library** on the Landing, alongside individual sources.
- Deleting a source removes it from any folders; deleting a folder leaves its sources intact.

## Non-goals / anti-goals (v1 — explicitly deferred)

- **Folder-level quiz / flashcards / mindmap** — these are chapter-structured per source; a folder has no unified chapter spine. In a folder you still open an individual source for those. (Folder-level versions are a later iteration.)
- **By-topic cross-file synthesis** of notes (merging the same concept from 3 files into one section) — the turbo.ai dream, but unreliable at v1. We organize folder notes **by source** with a synthesized intro; by-topic is a stretch goal.
- Gamification/XP for folder activity (mastery stays per-source, quiz-driven).
- Nested folders, sharing, re-ingesting/merging collections into one.

## Approaches considered

**Retrieval across sources**
1. **Query each member collection, then merge** *(chosen)* — reuse the existing per-source hybrid pipeline (`RetrievalServiceV2.query`) for each member, then merge the returned chunks (rerank the merged pool when the reranker is on, else interleave round-robin) and cap at k. No re-embedding, no new index; every chunk already carries its `book_title` for citation.
2. Re-embed all members into one combined collection per folder. Rejected — duplicates storage, needs re-ingest on every membership change, and loses per-source provenance.

**Folder notes**
1. **Map each source → a section, then a folder reduce** *(chosen)* — reuse `NotesEngine`'s per-chapter section generation per source (each source becomes one or more sections under its title), then one reduce pass for a folder-level hook + a de-duplicated glossary across all sources. By-source, reliable, reuses Notes.
2. Concatenate everything and re-synthesize by topic. Rejected for v1 (context limits + unreliable topic alignment across files).

**UI**
1. **A dedicated folder view** *(chosen)* — opening a folder shows its sources + a folder Chat + a folder Notes surface (no chapter rail, since a folder has no unified chapters). Simpler and honest about what a folder supports.
2. Fold folders into the existing Hub. Rejected — the Hub is built around one source's chapters-as-levels; a folder doesn't have those.

## How it works

### Backend

- **Data model** (`stores/sqlite_store.py`): `folders(id TEXT PK, name TEXT, created_at REAL)` and `folder_members(folder_id TEXT, book_id TEXT, PRIMARY KEY(folder_id, book_id))`. Methods: `create_folder(name) -> {id,name}`, `list_folders()`, `get_folder(id)`, `add_folder_member(id, book_id)`, `remove_folder_member(id, book_id)`, `delete_folder(id)`, `folder_book_ids(id) -> list[str]`, and `remove_book_from_all_folders(book_id)` (called from delete-a-source).
- **Retrieval** (`retrieval/service.py`): `query_folder(book_ids, query, k) -> list[chunk]` — per-book `query`, merge + cap (rerank merged pool if enabled, else interleave). Also `folder_chapter_chunks`-style helper not needed; Notes uses per-book chapter chunks directly.
- **Folder notes** (`folder_notes` concern, reusing `NotesEngine`): for each member book, build sections from its chapters (reuse `NotesEngine.generate_section` per chapter, or the whole-book `generate_notes`), then a folder reduce for hook + merged glossary. Stored keyed by folder id.
- **Endpoints**: `POST /folders` `{name}`; `GET /folders` (each with member summaries); `GET /folders/{id}`; `POST /folders/{id}/members` `{book_id}`; `DELETE /folders/{id}/members/{book_id}`; `DELETE /folders/{id}`; `POST /folders/{id}/chat` (folder RAG, streamed or plain, mirroring `/chat`); `POST /folders/{id}/notes/generate` (+`force`) and `GET /folders/{id}/notes`. `DELETE /book/{id}` also calls `remove_book_from_all_folders`.

### Frontend

- **Library** (`Landing`): a **Folders** section above the sources shelf — create a folder, folder cards (name + member count), click to open. A source card gains an "add to folder" affordance.
- **Folder view** (`FolderView.jsx`, a new `state.surface === 'folder'` with `state.activeFolder`): header with the folder name + back; a member list (add/remove sources); a **Chat** tab (folder-scoped RAG via `/folders/{id}/chat`) and a **Notes** tab (folder notes). Reuses `ChatPanel`/`Prose` patterns, pointed at folder endpoints.
- **api.js**: folder CRUD + `folderChat` + `generateFolderNotes`/`getFolderNotes`.

### Text mockup — Library with folders, and a folder view

```
  YOUR FOLDERS
  ┌───────────────────┐ ┌───────────────────┐
  │ 📂 Thermodynamics │ │ 📂 ML Lectures    │
  │ 3 sources         │ │ 5 sources         │
  └───────────────────┘ └───────────────────┘
  YOUR LIBRARY
  ┌──────────┐ ┌──────────┐ ┌──────────┐
  │ Lecture1 │ │ Lecture2 │ │ Textbook │  (+ add to folder)
  └──────────┘ └──────────┘ └──────────┘
──────────────────────────────────────────────
  ← library    📂 Thermodynamics            [Notes] [Chat]
  sources: Lecture1 ×  Lecture2 ×  Textbook ×   (+ add)
  > Ask across all 3 sources…
```

## Review focus (for the plan)

1. **Folder chat spans members** — a question answerable only from source B still retrieves B's chunks when A, B, C are in the folder; citations name the right source.
2. **Empty / single-source folder** — chat and notes work for a folder with one member and degrade cleanly (clear message) for a folder with zero members, no 500.
3. **Membership integrity** — adding the same source twice is idempotent; removing a source updates the view; deleting a source removes it from all folders (no dangling member rows).
4. **Delete-folder keeps sources** — deleting a folder removes the folder + its membership + folder notes, but leaves the member books and their per-source data intact.
5. **Folder notes cover every source** — generated notes include a section for each member; a member that yields nothing is skipped with a warning, not a crash.
6. **Stale localStorage** — a returning user with no `activeFolder`/`folder` surface loads without a crash.

## Build order (the plan will split these)

1. Folder storage (tables + CRUD + membership + cascade on source delete).
2. Folder endpoints (CRUD + membership) + wire source-delete cascade.
3. Folder retrieval (`query_folder`) + folder chat endpoint.
4. Folder notes (map-per-source → reduce) + endpoints.
5. Frontend Library folders (create, cards, add-to-folder) + api.
6. Frontend FolderView (members + folder chat + folder notes).

## Out of scope, noted

Folder-level quiz/flashcards/mindmap, by-topic note synthesis, nested folders, sharing, and folder XP — all later.

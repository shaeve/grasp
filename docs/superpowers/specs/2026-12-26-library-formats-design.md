# Feature #1 — Library + Multi-format upload (design)

First feature off the [grasp roadmap](2026-12-26-grasp-feature-roadmap.md). Branch `grasp-library-formats`, off `phase5-generation`. Dark theme only; no change to the gamification model.

## Intent / why

Students arrive with many files in many formats. Today the app accepts only PDF/DOCX/TXT and, after an upload, only shows the **one** source just added — there's no way to see or switch between everything you've uploaded. This feature makes the app usable as a shelf: upload slides and docs too, see all your sources, pick one, and delete ones you don't want.

## Goals

- Accept **`.pptx`, `.docx`, `.pdf`, `.txt`** uploads.
- Reject legacy binary **`.doc` / `.ppt`** with a clear "convert to .docx/.pptx" message (not a 500).
- A **Library** on the Landing: every uploaded source as a card; click to open it; upload stays available as "add a source".
- **Delete** a source (removes its vector collection, lexical index, and notes/quiz rows).

## Non-goals / anti-goals

- Accounts, sharing, cloud sync (single-user, local).
- Legacy binary `.doc` / `.ppt`, RTF, Pages/Keynote, images, audio/video.
- **Folders / course-packs** — that's feature #5, a separate design.
- Changing retrieval, chunking, or the gamification model.
- OCR tuning (the existing low-text-density PDF heuristic is unchanged).

## Approaches considered

1. **Extend the existing pipeline + add a Library view on the Landing** *(chosen)*. Docling already parses PPTX; `GET /books` already lists sources. The work is: widen the accept set, add `InputFormat.PPTX` to the Docling converter, add one `DELETE` endpoint, and build a Library UI that reuses the current book-load path. Smallest change, no new infrastructure.
2. **A separate "library" service / DB table.** Rejected — the books metadata store already is the library; a parallel store would duplicate it and drift.
3. **Client-only library from localStorage.** Rejected — the source of truth is the backend's `books_meta`; a client cache would miss sources uploaded elsewhere and can't delete server state.

## How it works

### Backend

- **`/upload` accept set** (`main.py`): `{.pdf, .docx, .txt}` → `{.pdf, .docx, .txt, .pptx}`. For `.doc` / `.ppt`, return `400` with "Please convert this file to .docx or .pptx and re-upload." (distinct from the generic "Unsupported file type").
- **Docling PPTX** (`ingestion/parsers/docling.py`): add `InputFormat.PPTX` to `allowed_formats`. `service._parse` already routes every non-`.txt` extension to Docling, so PPTX flows through with no routing change. PPTX has no PyMuPDF fallback (that's PDF-only); a Docling failure on PPTX surfaces as the normal ingest error.
- **`DELETE /book/{book_id}`**: new endpoint → `IngestionServiceV2.delete_book(book_id)` which removes the Chroma collection, the BM25 blob, the `books_meta` entry (persisted), and any notes/quiz rows for that book. `404` if the book is unknown. Returns `{deleted: book_id}`.

### Frontend

- **`api.js`**: add `deleteBook(id)` (DELETE `/book/{id}`). `listBooks()` already exists.
- **`Landing.jsx`**: on mount, `listBooks()` → render a **Library** section under the hero when the shelf is non-empty:
  - A grid of **source cards**: title (font-display), author/domain (small), `N chapters · M pages`, click to open (loads that book into the "Reading …" state, same path as after an upload). A small `×` on each card deletes it (with a confirm); deleting the currently-open source clears it.
  - The upload dropzone stays, labeled as adding a source.
  - Empty shelf → just the dropzone (today's behavior).
- Returning users see their shelf immediately (the list loads from the backend, independent of localStorage).

### Text mockup — Landing with a Library

```
                          grasp

               Ask whatever.
               I'll quote the source.

     Drop a PDF, Word, PowerPoint, or text file. Ask a
     question. Get the answer, with the exact line it came
     from, or an honest "not in here."

     YOUR LIBRARY
     ┌───────────────────┐ ┌───────────────────┐ ┌───────────────────┐
     │ Field Manual of … │ │ Intro to Thermo   │ │ Lecture 3 slides  │ ×
     │ Anonymous         │ │ R. Feynman        │ │ (pptx)            │
     │ 6 chapters · 42 p │ │ 11 chapters · 88p │ │ 1 chapter · 30 p  │
     └───────────────────┘ └───────────────────┘ └───────────────────┘

     ┌───────────────────────────────────────────────────────────────┐
     │   + Drop a file to add a source, or click to browse           │
     └───────────────────────────────────────────────────────────────┘
```

## Review focus (for the plan)

1. **`.pptx` ingests** — a PowerPoint upload reaches Docling (converter `allowed_formats` includes PPTX) and produces chunks; it doesn't fall through to "unsupported".
2. **`.doc` / `.ppt` rejected cleanly** — a 400 with the convert message, never a 500 or a silent accept.
3. **Delete is complete** — after delete, no orphan Chroma collection, no orphan BM25 blob, no orphan notes/quiz rows, and `GET /books` no longer lists it; deleting the open source clears `state.book`.
4. **Library on a cold start** — a returning user with stale localStorage (no `book`, old keys) loads the shelf without a crash; `book` may be null.
5. **Dedup** — re-uploading the same bytes dedups (existing `content_hash` path); the Library shows one card, not a duplicate.

## Out of scope for this feature, noted

Renaming a source, cover thumbnails, sort/search of the shelf — nice later, not now.

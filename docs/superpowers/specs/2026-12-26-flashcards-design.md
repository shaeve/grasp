# Feature #2 — Flashcards (design)

Second feature off the [grasp roadmap](2026-12-26-grasp-feature-roadmap.md). Branch `grasp-flashcards`, off `phase5-generation`. Dark theme only.

## Intent / why

After reading a source, students want to **drill** it — quick recall practice, not a quiz with grading and not a dense notes doc. Flashcards fill that gap: flip cards you self-grade, generated from the material on demand. This mirrors how the user studied on turbo.ai (revise from generated study aids).

## Goals

- Generate a **per-chapter deck** of flip cards from a source, on demand (like Quiz).
- Each card: a **front** (a term or a short recall question) and a **back** (the answer/definition), reworded from the source — not verbatim quotes.
- A **Flashcards** tab in the Hub with a flip UI: reveal, next/prev, a progress counter, and self-grade (**Know it** / **Again**), where "Again" cards come back before the deck is done.
- Finishing a deck's review awards **XP once per chapter** (study reward), consistent with the existing XP model.
- Deleting a source removes its decks too.

## Non-goals / anti-goals

- Spaced-repetition scheduling (SM-2, due dates) — v1 is a reviewable deck, not an SRS.
- Whole-book "mega decks" — decks are per chapter (matches the Hub's chapter-as-level model and the Quiz flow).
- Flashcards changing **mastery %** — mastery stays **quiz-driven** so the two don't double-count; flashcards grant XP only.
- Editing/authoring cards by hand; images on cards.

## Approaches considered

1. **Per-chapter decks, mirroring Quiz + Notes** *(chosen)*. Reuse `retriever.get_chapter_chunks` for the source text, a `complete()`-based engine like `NotesEngine`, SQLite storage like notes, and a Hub tab + per-chapter trigger like Quiz. No new infrastructure; consistent with everything already there.
2. **Whole-book deck.** Rejected — doesn't fit the chapter-level Hub, and one giant generation is slower and less focused.
3. **Derive cards from the already-generated Notes.** Rejected — Notes is a synthesized narrative; card quality is better straight from the chapter chunks, and it wouldn't require Notes to exist first.

## How it works

### Backend

- **`flashcards_engine.py`** — `FlashcardsEngine.generate(book_title, chapter, chapter_title, chunks, count=12) -> list[{front, back}]`. One `complete()` call over the chapter's chunks asking for ~`count` cards as JSON `[{"front": "...", "back": "..."}]`; reworded, no em dashes, deduped. Degrades to `[]` on a parse failure (logged), never raises.
- **Storage** — new `flashcards` table in `SQLiteStore`, keyed by `(book_id, chapter)`, payload = the card list. Methods: `get_flashcards(book_id, chapter)`, `put_flashcards(book_id, chapter, cards)`, `delete_flashcards_for_book(book_id)`.
- **Endpoints**:
  - `POST /flashcards/generate` `{book_id, chapter, count?, force?}` → 404 if no book; returns the stored deck unless `force`; else generates (from `retriever.get_chapter_chunks`), stores, returns `{book_id, chapter, chapter_title, cards}`.
  - `GET /flashcards/{book_id}/{chapter}` → stored deck or 404.
- **Cleanup** — `DELETE /book/{id}` also calls `store.delete_flashcards_for_book(book_id)`.

### Frontend

- **`api.js`** — `generateFlashcards({book_id, chapter, count?, force?})`, `getFlashcards(book_id, chapter)`.
- **`progress.js`** — `awardXp` gains `flashcards_reviewed: 15`. New `grantFlashcardsXp(progress, bookId, chapter)` awards it once per `"bookId:chapter"` (tracked in `progress.flashcardsGranted[]`), same shape as `grantNotesXp`.
- **`AppContext`** — `initial` gains `flashcards: null` and `progress.flashcardsGranted: []`.
- **`FlashcardsPanel.jsx`** — reads the deck for `state.activeChapter`; a card with click-to-flip, `Know it` / `Again` buttons, a `3 / 12` counter, and a Generate / Regenerate control. "Again" re-queues the card; when every card has been marked, the deck is done → `grantFlashcardsXp` fires once.
- **`Hub.jsx`** — a `runFlashcards(n)` (mirrors `runQuiz`) and a per-chapter `FLASHCARDS →` button next to `TAKE QUIZ`. **`TabSwitcher`** gains a `Flashcards` tab.

### Text mockup — a flip card in the Hub

```
  Flashcards · Chapter 2: Vessels of the Guild            3 / 12

        ┌───────────────────────────────────────────┐
        │                                           │
        │   What distinguishes a saltglass hull     │
        │   from a stormwood hull?                   │
        │                                           │
        │              (click to flip)              │
        └───────────────────────────────────────────┘

             [ Again ]            [ Know it ]
```

## Review focus (for the plan)

1. **Bad model output degrades, not crashes** — a non-JSON or empty completion yields an empty deck + a warning, not a 500.
2. **XP once per chapter deck** — reviewing the same deck again (or re-opening it) does not re-award; a different chapter does award. (`flashcardsGranted` guard.)
3. **No mastery drift** — generating or reviewing flashcards never changes `progress.mastery`.
4. **Delete cleans decks** — after deleting a source, its `flashcards` rows are gone and `GET /flashcards/{id}/{ch}` 404s.
5. **Deck with no chapter content** — generating for a chapter with no retrievable chunks returns an empty deck with a clear "no cards" state, not an error.
6. **Stale localStorage** — a returning user whose stored `progress` predates this feature (no `flashcardsGranted`) reviews a deck without a crash (guard treats missing as empty).

## Out of scope, noted

Spaced repetition, cross-chapter/whole-book decks, manual card editing, and card images — all later, not now.

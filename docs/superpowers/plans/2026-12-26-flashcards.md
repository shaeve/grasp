# Flashcards Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Per-chapter flashcard decks generated from a source, reviewed with a flip + self-grade UI in the Hub, awarding XP once per chapter (no mastery change).

**Architecture:** Backend mirrors Notes — a `complete()`-based `FlashcardsEngine`, SQLite storage, `generate`/`get` endpoints, plus delete-cleanup. Frontend adds pure gamification/queue logic (TDD), then a `FlashcardsPanel` + a Hub tab and per-chapter trigger (mirrors Quiz).

**Tech Stack:** FastAPI, Groq via `generation/llm.complete`, SQLite (stdlib), Vite + React + Tailwind, vitest.

**Spec:** docs/superpowers/specs/2026-12-26-flashcards-design.md

## Global Constraints

- Dark theme only. Flashcards grant XP only — they NEVER change `progress.mastery` (mastery stays quiz-driven).
- Keep the localStorage key `book-professor-state-v1`. Returning users whose stored `progress` lacks `flashcardsGranted` must not crash (guard treats missing as `[]`).
- Generated card text must not use em dashes (prompt instruction), consistent with the Notes copy rule.
- Backend endpoint tests that `import main` set `CHROMA_PERSIST_DIR`, `STATE_DB_PATH`, `UPLOAD_DIR` to tmp dirs BEFORE import (as `test_notes_endpoints.py` does); pure engine/store tests avoid importing `main`.
- Branch `grasp-flashcards`. Commit messages end with `Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>`.
- Backend tests: `cd backend && /d/AskTheBook/.venv/Scripts/python.exe -m pytest tests/unit/test_flashcards.py tests/unit/test_flashcards_endpoints.py -q -p no:warnings`. Frontend: `cd frontend && npx vitest run`.

## Review Focus

1. **Bad model output degrades** — a non-JSON / empty / malformed completion yields an empty deck + log, never a 500. (Task 1.)
2. **XP once per chapter deck** — re-reviewing or re-opening the same `book:chapter` deck does not re-award; a different chapter does. (Task 3.)
3. **No mastery drift** — `grantFlashcardsXp` changes `xp`/`flashcardsGranted` only, never `mastery`. (Task 3.)
4. **Delete cleans decks** — after `DELETE /book/{id}`, that book's flashcards rows are gone and `GET /flashcards/{id}/{ch}` 404s. (Task 2.)
5. **Empty chapter content** — generating for a chapter with no chunks returns `[]` and the panel shows a "no cards" state, not an error. (Task 1 + Task 4 manual.)
6. **Stale localStorage** — a returning user with no `flashcardsGranted` reviews a deck without crashing. (Task 3.)

---

### Task 1: FlashcardsEngine + SQLite storage

**Files:**
- Create: `backend/flashcards_engine.py`
- Modify: `backend/stores/sqlite_store.py`
- Test: `backend/tests/unit/test_flashcards.py`

**Interfaces:**
- Produces: `FlashcardsEngine(completion=complete)`; `.generate(book_title, chapter, chapter_title, chunks, count=12) -> list[{front, back}]` (degrades to `[]`, never raises). `SQLiteStore.get_flashcards(book_id, chapter) -> list|None`, `.put_flashcards(book_id, chapter, cards) -> None`, `.delete_flashcards_for_book(book_id) -> int`.

- [ ] **Step 1: Write failing tests** `test_flashcards.py`:

```python
from flashcards_engine import FlashcardsEngine
from stores.sqlite_store import SQLiteStore

CH = [{"text": "A saltglass hull is forged from fused sea-glass; a stormwood hull is grown."}]

def _engine(reply):
    return FlashcardsEngine(completion=lambda *a, **k: reply)

def test_generate_parses_front_back():
    cards = _engine('[{"front":"Q1","back":"A1"},{"front":"Q2","back":"A2"}]').generate("B",2,"T",CH)
    assert cards == [{"front":"Q1","back":"A1"},{"front":"Q2","back":"A2"}]

def test_generate_caps_count():
    reply = "[" + ",".join('{"front":"f","back":"b"}' for _ in range(20)) + "]"
    assert len(_engine(reply).generate("B",2,"T",CH,count=5)) == 5

def test_generate_drops_incomplete_cards():
    cards = _engine('[{"front":"ok","back":"y"},{"front":"nob"},{"back":"nofront"}]').generate("B",2,"T",CH)
    assert cards == [{"front":"ok","back":"y"}]

def test_generate_bad_json_returns_empty():
    assert _engine("sorry, here are cards:").generate("B",2,"T",CH) == []

def test_generate_empty_chunks_returns_empty():
    calls = []
    eng = FlashcardsEngine(completion=lambda *a, **k: calls.append(1) or "[]")
    assert eng.generate("B",2,"T",[]) == [] and calls == []

def test_generate_swallows_completion_error():
    def boom(*a, **k): raise RuntimeError("api down")
    assert FlashcardsEngine(completion=boom).generate("B",2,"T",CH) == []

def test_flashcards_store_roundtrip(tmp_path):
    s = SQLiteStore(db_path=tmp_path/"s.sqlite3")
    s.put_flashcards("bk", 1, [{"front":"f","back":"b"}])
    assert s.get_flashcards("bk", 1) == [{"front":"f","back":"b"}]
    assert s.get_flashcards("bk", 2) is None

def test_delete_flashcards_for_book_scopes(tmp_path):
    s = SQLiteStore(db_path=tmp_path/"s.sqlite3")
    s.put_flashcards("A",1,[{"front":"f","back":"b"}]); s.put_flashcards("A",2,[{"front":"f","back":"b"}])
    s.put_flashcards("B",1,[{"front":"f","back":"b"}])
    assert s.delete_flashcards_for_book("A") == 2
    assert s.get_flashcards("A",1) is None and s.get_flashcards("B",1) is not None
```

- [ ] **Step 2: Run, verify fail** — Run: backend test cmd on `test_flashcards.py`. Expected: FAIL (modules/methods missing).

- [ ] **Step 3: Implement the engine** — `flashcards_engine.py` with local `_strip_fences` / `_safe_json_load` / `_format_chunks` (same shape as `notes_engine.py`). `generate`: return `[]` if the joined chunk text is blank; else `complete([...])` inside try/except (→ `[]` on error), `_safe_json_load`, keep only dict items with non-empty `front` and `back` (coerced to stripped str), cap to `count`. Prompt asks for a JSON array of `{"front","back"}`, reworded, no em dashes.

- [ ] **Step 4: Implement storage** — add a `flashcards(book_id TEXT, chapter INTEGER, payload TEXT, created_at REAL, PRIMARY KEY(book_id, chapter))` table in `_init_db`; `put_flashcards` (upsert), `get_flashcards` (JSON-load or None), `delete_flashcards_for_book` (`DELETE ... WHERE book_id = ?`, return `rowcount`).

- [ ] **Step 5: Run, verify pass** — Expected: PASS.

- [ ] **Step 6: Commit** — `git add backend/flashcards_engine.py backend/stores/sqlite_store.py backend/tests/unit/test_flashcards.py` ; commit "Task 1: FlashcardsEngine + SQLite flashcards storage".

---

### Task 2: Endpoints + delete cleanup

**Files:**
- Modify: `backend/main.py`
- Test: `backend/tests/unit/test_flashcards_endpoints.py`

**Interfaces:**
- Consumes: `FlashcardsEngine`, `store`, `retriever.get_chapter_chunks`, `ingestion.get_book`.
- Produces: `POST /flashcards/generate` `{book_id, chapter, count?=12, force?=False}`; `GET /flashcards/{book_id}/{chapter}`; delete endpoint also clears flashcards.

- [ ] **Step 1: Write failing tests** `test_flashcards_endpoints.py` (tmp-env isolation, `import main`), fixture swaps `main.store` for a tmp `SQLiteStore`:

```python
def test_generate_unknown_book_404(client, monkeypatch):
    monkeypatch.setattr(main.ingestion, "get_book", lambda b: None)
    assert client.post("/flashcards/generate", json={"book_id":"x","chapter":1}).status_code == 404

def test_generate_then_get_roundtrips(client, monkeypatch):
    monkeypatch.setattr(main.ingestion, "get_book", lambda b: {"book_id":"b","chapters":[{"number":1,"title":"A"}],"book_summary":{"title":"T"}})
    monkeypatch.setattr(main.retriever, "get_chapter_chunks", lambda b,c: [{"text":"x"}])
    monkeypatch.setattr(main.flashcards_engine, "generate", lambda **k: [{"front":"f","back":"b"}])
    assert client.post("/flashcards/generate", json={"book_id":"b","chapter":1}).json()["cards"] == [{"front":"f","back":"b"}]
    assert client.get("/flashcards/b/1").json()["cards"] == [{"front":"f","back":"b"}]

def test_cached_unless_force(client, monkeypatch):
    monkeypatch.setattr(main.ingestion, "get_book", lambda b: {"book_id":"b","chapters":[{"number":1,"title":"A"}],"book_summary":{"title":"T"}})
    monkeypatch.setattr(main.retriever, "get_chapter_chunks", lambda b,c: [{"text":"x"}])
    calls = []
    def gen(**k): calls.append(1); return [{"front":str(len(calls)),"back":"b"}]
    monkeypatch.setattr(main.flashcards_engine, "generate", gen)
    client.post("/flashcards/generate", json={"book_id":"b","chapter":1})
    client.post("/flashcards/generate", json={"book_id":"b","chapter":1})           # cached
    client.post("/flashcards/generate", json={"book_id":"b","chapter":1,"force":True})  # regen
    assert len(calls) == 2

def test_delete_book_removes_flashcards(client, monkeypatch):
    main.ingestion.legacy.books_meta["fbk"] = {"book_id":"fbk","collection":"none"}
    main.store.put_flashcards("fbk", 1, [{"front":"f","back":"b"}])
    assert client.delete("/book/fbk").status_code == 200
    assert client.get("/flashcards/fbk/1").status_code == 404
```

- [ ] **Step 2: Run, verify fail** — Expected: FAIL (routes missing; delete doesn't clear flashcards).

- [ ] **Step 3: Implement** — in `main.py`: `from flashcards_engine import FlashcardsEngine`; `flashcards_engine = FlashcardsEngine()`; a `FlashcardsRequest(BaseModel){book_id; chapter; count: int = 12; force: bool = False}`.
  - `POST /flashcards/generate`: 404 if no book; `existing = store.get_flashcards(book_id, chapter)`; if `existing is not None and not force` return the stored envelope; else `chunks = retriever.get_chapter_chunks(book_id, chapter)`, `cards = flashcards_engine.generate(book_title=…, chapter=…, chapter_title=…(from book["chapters"]), chunks=chunks)`, `store.put_flashcards(...)`, return `{book_id, chapter, chapter_title, cards}`.
  - `GET /flashcards/{book_id}/{chapter}`: stored deck → `{book_id, chapter, cards}`; else 404.
  - In `delete_book` endpoint, add `store.delete_flashcards_for_book(book_id)`.

- [ ] **Step 4: Run, verify pass** — Expected: PASS.

- [ ] **Step 5: Commit** — `git add backend/main.py backend/tests/unit/test_flashcards_endpoints.py` ; commit "Task 2: flashcards endpoints + delete cleanup".

---

### Task 3: Frontend pure logic (XP grant, review queue, api)

**Files:**
- Modify: `frontend/src/lib/progress.js`
- Modify: `frontend/src/lib/progress.test.js`
- Create: `frontend/src/lib/flashcards.js`
- Create: `frontend/src/lib/flashcards.test.js`
- Modify: `frontend/src/api.js`

**Interfaces:**
- Produces: `grantFlashcardsXp(progress, bookId, chapter)` (awards `flashcards_reviewed` once per `"bookId:chapter"`); `advanceQueue(remaining, grade)` and `isDeckDone(remaining)`; `generateFlashcards(payload)`, `getFlashcards(bookId, chapter)`.

- [ ] **Step 1: Write failing tests** — in `progress.test.js` add:

```js
test('grantFlashcardsXp awards once per book:chapter, never touches mastery', () => {
  const p0 = { mastery: { 1: 40 }, xp: 10, flashcardsGranted: [] }
  const p1 = grantFlashcardsXp(p0, 'bk', 2)
  expect(p1.xp).toBe(25); expect(p1.mastery).toEqual({ 1: 40 })
  expect(grantFlashcardsXp(p1, 'bk', 2).xp).toBe(25)      // same deck: no re-award
  expect(grantFlashcardsXp(p1, 'bk', 3).xp).toBe(40)      // other chapter: awards
})
test('grantFlashcardsXp tolerates missing flashcardsGranted', () => {
  expect(grantFlashcardsXp({ xp: 0 }, 'bk', 1).xp).toBe(15)
})
```

and `flashcards.test.js`:

```js
import { advanceQueue, isDeckDone } from './flashcards.js'
test('know drops the current card', () => { expect(advanceQueue([0,1,2],'know')).toEqual([1,2]) })
test('again moves current to the back', () => { expect(advanceQueue([0,1,2],'again')).toEqual([1,2,0]) })
test('isDeckDone when empty', () => { expect(isDeckDone([])).toBe(true); expect(isDeckDone([0])).toBe(false) })
```

- [ ] **Step 2: Run, verify fail** — Run: `cd frontend && npx vitest run src/lib/progress.test.js src/lib/flashcards.test.js`. Expected: FAIL.

- [ ] **Step 3: Implement** — `progress.js`: add `flashcards_reviewed: 15` to `XP_EVENT`; add `grantFlashcardsXp(progress, bookId, chapter)` guarded by `progress.flashcardsGranted || []` with key `` `${bookId}:${chapter}` `` (same shape as `grantNotesXp`, awarding `'flashcards_reviewed'`). `flashcards.js`: `advanceQueue(remaining, grade)` → `grade==='again' ? [...remaining.slice(1), remaining[0]] : remaining.slice(1)`; `isDeckDone(remaining)` → `remaining.length === 0`. `api.js`: `generateFlashcards(payload)` (POST `/flashcards/generate`) and `getFlashcards(id, ch)` (`/flashcards/${id}/${ch}`).

- [ ] **Step 4: Run, verify pass** — Expected: PASS.

- [ ] **Step 5: Commit** — `git add frontend/src/lib/progress.js frontend/src/lib/progress.test.js frontend/src/lib/flashcards.js frontend/src/lib/flashcards.test.js frontend/src/api.js` ; commit "Task 3: flashcards XP grant + review queue + api".

---

### Task 4: FlashcardsPanel + Hub trigger + tab + context

**Files:**
- Create: `frontend/src/components/FlashcardsPanel.jsx`
- Modify: `frontend/src/components/Hub.jsx`
- Modify: `frontend/src/components/TabSwitcher.jsx`
- Modify: `frontend/src/context/AppContext.jsx`

**Interfaces:**
- Consumes: Task 3's `generateFlashcards`/`getFlashcards`, `advanceQueue`/`isDeckDone`, `grantFlashcardsXp`; `state.flashcards`, `state.activeChapter`.

- [ ] **Step 1: Context + tab** — `AppContext` `initial`: add `flashcards: null` and `flashcardsGranted: []` inside `progress`. `TabSwitcher` `TABS`: add `{ key: 'flashcards', label: 'Flashcards' }` after Quiz.

- [ ] **Step 2: Hub trigger** — add `runFlashcards(n)` (mirrors `runQuiz`): `update({ activeTab:'flashcards', flashcards:{ status:'generating', chapter:n } })`, then `generateFlashcards({book_id, chapter:n})` → `update({ flashcards: deck })` (or `{status:'error'}`). Add a per-chapter `FLASHCARDS →` button next to `TAKE QUIZ`. Render `{state.activeTab === 'flashcards' && <FlashcardsPanel />}`.

- [ ] **Step 3: Panel** — `FlashcardsPanel.jsx`: if no deck for `state.activeChapter` (or `state.flashcards.chapter !== activeChapter`), show a Generate control (calls the Hub path via `update`/api) and the empty/"no cards" state when `cards` is `[]`; while `status==='generating'`, a loading state. With a deck: local review state `remaining` (indices, init `cards.map((_,i)=>i)`) + `flipped`; show the current card (front, click to flip to back), a `done/total` counter, `Again`/`Know it` buttons calling `setRemaining(advanceQueue(remaining, grade))` and resetting `flipped`; when `isDeckDone(remaining)` becomes true, call `setState(s => ({...s, progress: grantFlashcardsXp(s.progress, book.book_id, chapter)}))` exactly once and show a "deck complete" state with a Review-again / Regenerate control.

- [ ] **Step 4: Build + manual smoke** — Run: `cd frontend && npm run build`. Expected: clean. Then the final-verification smoke.

- [ ] **Step 5: Commit** — `git add frontend/src/components/FlashcardsPanel.jsx frontend/src/components/Hub.jsx frontend/src/components/TabSwitcher.jsx frontend/src/context/AppContext.jsx` ; commit "Task 4: FlashcardsPanel + Hub tab/trigger".

---

## Final Verification

- [ ] `cd backend && …pytest tests/unit/test_flashcards.py tests/unit/test_flashcards_endpoints.py -q -p no:warnings` → pass.
- [ ] `cd backend && …pytest tests/unit -q -p no:warnings` → whole backend suite still green.
- [ ] `cd frontend && npx vitest run` → all pass.
- [ ] `cd frontend && npm run build` → clean.
- [ ] Manual smoke (needs the grasp backend; port 8000 must be free): in the Hub, a chapter's `FLASHCARDS →` generates a deck → flip a card → Know it / Again advance → finishing awards XP once (re-opening the same deck does not re-award) → a different chapter also grants → mastery % is unchanged throughout → deleting the source removes its decks.

# Library + Multi-format Upload Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Accept PPTX/DOCX/PDF/TXT uploads and give the Landing a Library of all uploaded sources (open / delete), reusing the existing books store.

**Architecture:** Backend — enable PPTX in the Docling converter, widen the `/upload` gate, add one `DELETE /book/{id}` that cleans up Chroma + BM25 + notes/quiz. Frontend — a `Library` section on the Landing fed by the existing `GET /books` (metas are complete, so no per-book fetch), plus a `deleteBook` call.

**Tech Stack:** FastAPI, Docling, ChromaDB, SQLite (stdlib), Vite + React + Tailwind, vitest.

**Spec:** docs/superpowers/specs/2026-12-26-library-formats-design.md

## Global Constraints

- Dark theme only. No change to the gamification model, retrieval, or chunking.
- Keep the localStorage key `book-professor-state-v1`.
- Backend endpoint tests that `import main` MUST set `CHROMA_PERSIST_DIR`, `STATE_DB_PATH`, and `UPLOAD_DIR` to tmp dirs BEFORE importing `main` (eager heavy import), exactly as `backend/tests/unit/test_notes_endpoints.py` already does.
- Branch `grasp-library-formats`. Commit messages end with `Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>`.
- Backend test command: `cd backend && python -m pytest tests/unit/test_upload_formats.py tests/unit/test_delete_book.py -q`. Frontend: `cd frontend && npx vitest run`.

## Review Focus

1. **PPTX actually enabled** — a `.pptx` reaches Docling instead of the "unsupported" gate; the converter's `allowed_formats` includes `InputFormat.PPTX`. (Task 1 test.)
2. **Legacy binary rejected cleanly** — `.doc` / `.ppt` return `400` with the convert message, never a `500` or silent accept. (Task 1 test.)
3. **Delete leaves no orphans** — after delete: no Chroma collection, no BM25 blob, no notes row, no quiz rows for that book, and `GET /books` omits it. (Task 2 tests.)
4. **Deleting the open source clears it** — removing the currently-loaded book sets `state.book` to null so the UI doesn't render a dead source. (Task 3; verified in manual smoke.)
5. **Cold start with stale localStorage** — a returning user whose stored state predates this feature loads the shelf without a crash; `book` may be null. (Task 3; verified in manual smoke.)

---

### Task 1: Multi-format upload (enable PPTX, reject legacy binary)

**Files:**
- Modify: `backend/ingestion/parsers/docling.py`
- Modify: `backend/main.py`
- Test: `backend/tests/unit/test_upload_formats.py`

**Interfaces:**
- Produces: `/upload` accepts `.pdf .docx .txt .pptx`; `.doc`/`.ppt` → 400 "Please convert this file to .docx or .pptx and re-upload."; other → 400 "Unsupported file type: {suffix}".

- [ ] **Step 1: Write failing tests** in `test_upload_formats.py` (tmp-env isolation before `import main`):

```python
def test_docling_converter_allows_pptx():
    from ingestion.parsers.docling import DoclingParser
    from docling.datamodel.base_models import InputFormat
    conv = DoclingParser()._converter(do_ocr=False)
    assert InputFormat.PPTX in conv.allowed_formats

def test_pptx_passes_upload_gate(client, monkeypatch):
    monkeypatch.setattr(main.ingestion, "ingest", lambda *a, **k: {"book_id": "x"})
    r = client.post("/upload", files={"file": ("deck.pptx", b"x", "application/vnd.openxmlformats-officedocument.presentationml.presentation")})
    assert r.status_code == 200

def test_doc_rejected_with_convert_message(client):
    r = client.post("/upload", files={"file": ("old.doc", b"x", "application/msword")})
    assert r.status_code == 400 and "convert" in r.json()["detail"].lower()

def test_ppt_rejected_with_convert_message(client):
    r = client.post("/upload", files={"file": ("old.ppt", b"x", "application/vnd.ms-powerpoint")})
    assert r.status_code == 400 and "convert" in r.json()["detail"].lower()

def test_unknown_ext_rejected_generically(client):
    r = client.post("/upload", files={"file": ("f.xyz", b"x", "application/octet-stream")})
    assert r.status_code == 400 and "unsupported" in r.json()["detail"].lower()
```

Provide a `client` fixture returning `TestClient(main.app)` and a module-level `import main` after the tmp-env setup.

- [ ] **Step 2: Run tests, verify they fail** — Run: `cd backend && python -m pytest tests/unit/test_upload_formats.py -q`. Expected: FAIL (PPTX not in allowed_formats; `.pptx`/`.doc`/`.ppt` hit the current generic gate).

- [ ] **Step 3: Enable PPTX in the converter** — in `docling.py`, add `InputFormat.PPTX` to the `allowed_formats` list in `_converter`.

- [ ] **Step 4: Widen + branch the upload gate** — in `main.py` `/upload`, accept `{".pdf", ".docx", ".txt", ".pptx"}`; before the generic rejection, if `suffix in {".doc", ".ppt"}` raise `HTTPException(400, "Please convert this file to .docx or .pptx and re-upload.")`.

- [ ] **Step 5: Run tests, verify pass** — Run: `cd backend && python -m pytest tests/unit/test_upload_formats.py -q`. Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add backend/ingestion/parsers/docling.py backend/main.py backend/tests/unit/test_upload_formats.py
git commit -m "Task 1: accept .pptx (enable Docling PPTX), reject legacy .doc/.ppt"
```

---

### Task 2: Delete a source (DELETE /book/{id} + cleanup)

**Files:**
- Modify: `backend/retrieval/bm25.py` (add `delete`)
- Modify: `backend/stores/sqlite_store.py` (add `delete_notes`, `delete_quizzes_for_book`)
- Modify: `backend/ingestion/service.py` (add `delete_book`)
- Modify: `backend/main.py` (add `DELETE /book/{book_id}`)
- Test: `backend/tests/unit/test_delete_book.py`

**Interfaces:**
- Consumes: `legacy.books_meta` (dict keyed by book_id; meta has `"collection"`), `legacy.client.delete_collection`, `legacy._save_meta`, `BM25Store`, `SQLiteStore`.
- Produces: `BM25Store.delete(book_id) -> None`; `SQLiteStore.delete_notes(book_id) -> None`; `SQLiteStore.delete_quizzes_for_book(book_id) -> int`; `IngestionServiceV2.delete_book(book_id) -> bool`; `DELETE /book/{book_id}` → `404` if unknown else `{"deleted": book_id}`.

- [ ] **Step 1: Write failing unit tests** in `test_delete_book.py`:

```python
def test_bm25_delete_removes_index(tmp_path):
    s = BM25Store(db_path=tmp_path/"b.sqlite3")
    s.put("bk", BM25Index(chunk_ids=["c0"], texts=["t"], metadatas=[{}]))
    s.delete("bk")
    assert s.get("bk") is None

def test_delete_notes(tmp_path):
    s = SQLiteStore(db_path=tmp_path/"s.sqlite3")
    s.put_notes("bk", {"ok": 1}); s.delete_notes("bk")
    assert s.get_notes("bk") is None

def test_delete_quizzes_for_book_scopes_by_book(tmp_path):
    s = SQLiteStore(db_path=tmp_path/"s.sqlite3")
    s.put_quiz("q1", {"book_id": "A"}); s.put_quiz("q2", {"book_id": "B"})
    n = s.delete_quizzes_for_book("A")
    assert n == 1 and s.get_quiz("q1") is None and s.get_quiz("q2") is not None
```

Plus endpoint tests (tmp-env isolation, `import main`):

```python
def test_delete_unknown_book_404(client):
    assert client.delete("/book/nope").status_code == 404

def test_delete_known_book_removes_it(client):
    main.ingestion.legacy.books_meta["testbk"] = {"book_id": "testbk", "collection": "missing_coll"}
    r = client.delete("/book/testbk")
    assert r.status_code == 200 and r.json()["deleted"] == "testbk"
    assert main.ingestion.get_book("testbk") is None
```

- [ ] **Step 2: Run tests, verify they fail** — Run: `cd backend && python -m pytest tests/unit/test_delete_book.py -q`. Expected: FAIL (methods/endpoint missing).

- [ ] **Step 3: Implement the primitives** —
  - `BM25Store.delete(book_id)`: `DELETE FROM bm25 WHERE book_id = ?` and `self._cache.pop(book_id, None)`.
  - `SQLiteStore.delete_notes(book_id)`: `DELETE FROM notes WHERE book_id = ?`.
  - `SQLiteStore.delete_quizzes_for_book(book_id)`: select `quiz_id, payload` from quizzes, JSON-parse each, delete those whose `payload["book_id"] == book_id`; return the count deleted.
  - `IngestionServiceV2.delete_book(book_id)`: look up `self.legacy.books_meta.get(book_id)`; if absent return `False`; else try `self.legacy.client.delete_collection(meta.get("collection",""))` (swallow exceptions), `self.bm25_store.delete(book_id)`, `self.legacy.books_meta.pop(book_id, None)`, `self.legacy._save_meta()`, return `True`.

- [ ] **Step 4: Add the endpoint** — in `main.py`, `@app.delete("/book/{book_id}")`: if `ingestion.get_book(book_id)` is None → `HTTPException(404)`; else `ingestion.delete_book(book_id)`, `store.delete_notes(book_id)`, `store.delete_quizzes_for_book(book_id)`, return `{"deleted": book_id}`.

- [ ] **Step 5: Run tests, verify pass** — Run: `cd backend && python -m pytest tests/unit/test_delete_book.py -q`. Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add backend/retrieval/bm25.py backend/stores/sqlite_store.py backend/ingestion/service.py backend/main.py backend/tests/unit/test_delete_book.py
git commit -m "Task 2: DELETE /book/{id} with Chroma+BM25+notes+quiz cleanup"
```

---

### Task 3: Frontend Library (shelf, open, delete) + Landing integration

**Files:**
- Modify: `frontend/src/api.js` (add `deleteBook`)
- Create: `frontend/src/lib/library.js` (`sourceCardText`)
- Create: `frontend/src/lib/library.test.js`
- Create: `frontend/src/components/Library.jsx`
- Modify: `frontend/src/components/Landing.jsx`

**Interfaces:**
- Consumes: `listBooks()` (exists) returns `{books: [meta...]}`; each meta has `book_summary.{title,author,domain}`, `chapters[]`, `page_count`.
- Produces: `deleteBook(id)` (DELETE `/book/{id}`); `sourceCardText(book) -> {title, byline, meta}`; `<Library books onOpen onDelete />`.

- [ ] **Step 1: Write failing test** `library.test.js`:

```js
import { sourceCardText } from './library.js'
test('sourceCardText singular/plural + byline fallback', () => {
  const r = sourceCardText({ book_summary: { title: 'X', domain: 'Physics' }, chapters: [{}], page_count: 1 })
  expect(r.title).toBe('X'); expect(r.byline).toBe('Physics')
  expect(r.meta).toBe('1 chapter · 1 page')
})
test('sourceCardText plural + author precedence + missing fields', () => {
  const r = sourceCardText({ book_summary: { title: 'Y', author: 'A', domain: 'D' }, chapters: [{},{}], page_count: 9 })
  expect(r.byline).toBe('A'); expect(r.meta).toBe('2 chapters · 9 pages')
  const e = sourceCardText({})
  expect(e.title).toBe('Untitled'); expect(e.meta).toBe('0 chapters · 0 pages')
})
```

- [ ] **Step 2: Run, verify fail** — Run: `cd frontend && npx vitest run src/lib/library.test.js`. Expected: FAIL (module missing).

- [ ] **Step 3: Implement `sourceCardText`** in `library.js` — title = `book?.book_summary?.title || 'Untitled'`; byline = `author || domain || ''`; meta = `${n} ${n===1?'chapter':'chapters'} · ${p} ${p===1?'page':'pages'}` with `n = book?.chapters?.length || 0`, `p = book?.page_count || 0`.

- [ ] **Step 4: Run, verify pass** — Run: `cd frontend && npx vitest run src/lib/library.test.js`. Expected: PASS.

- [ ] **Step 5: Implement the UI** (no component test harness in this repo — verified by build + manual smoke; ledger a ruling):
  - `api.js`: `export const deleteBook = (id) => jsonFetch('/book/' + id, { method: 'DELETE' })`.
  - `Library.jsx`: props `{ books, activeId, onOpen, onDelete }`. "YOUR LIBRARY" heading + a responsive grid of cards from `sourceCardText`; the active card is highlighted; each card has a `×` that `window.confirm`s then calls `onDelete(book.book_id)`; clicking the card body calls `onOpen(book)`.
  - `Landing.jsx`: add `useEffect` → `listBooks()` into local `library` state on mount; a `refresh()` helper. Render `<Library>` after the subhead when `library.length > 0` (independent of `state.book`). `onOpen(book)` = `update({ book, activeChapter:null, chat:{messages:[],sessionId:null}, quiz:null, notes:null, studentAnswers:{} })`. `onDelete(id)` = `await deleteBook(id); await refresh(); if (id === state.book?.book_id) update({ book:null, chat:{messages:[],sessionId:null} })`. After a successful upload in `handleFile`, call `refresh()` too. Update the file `accept` to `.pdf,.docx,.txt,.pptx` and the subhead/dropzone copy to mention PowerPoint.

- [ ] **Step 6: Build + manual smoke** — Run: `cd frontend && npm run build`. Expected: clean. Then the final-verification smoke below.

- [ ] **Step 7: Commit**

```bash
git add frontend/src/api.js frontend/src/lib/library.js frontend/src/lib/library.test.js frontend/src/components/Library.jsx frontend/src/components/Landing.jsx
git commit -m "Task 3: Landing Library (shelf, open, delete) + .pptx accept"
```

---

## Final Verification

- [ ] `cd backend && python -m pytest tests/unit/test_upload_formats.py tests/unit/test_delete_book.py -q` → all pass.
- [ ] `cd frontend && npx vitest run` → all pass (including pre-existing progress tests).
- [ ] `cd frontend && npm run build` → clean.
- [ ] Manual smoke (needs the grasp backend running — port 8000 must be free): upload a PDF and a PPTX → both appear as cards in the Library; click a card → it opens into "Reading …" with working chat; `×` on a card → confirm → it disappears and its notes/quiz are gone; delete the open source → it clears; reload with old localStorage → no crash, shelf loads. Legacy `.doc` → clear "convert" message.

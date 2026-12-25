# Notes Feature Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Generate a comprehensive, reworded study note from an uploaded book and show it in a Notes view.

**Architecture:** Map-reduce over a book's chapters — one LLM call per chapter turns that chapter's *full* chunks into a clean Markdown section (map), one final call produces a hook + de-duplicated Key Terms glossary (reduce). All model calls route through one `complete()` choke-point so a future multi-provider layer drops in with no feature rewrite. The assembled envelope is persisted in SQLite (keyed by `book_id`) and rendered with the existing Markdown component.

**Tech Stack:** Python / FastAPI, Groq (`openai/gpt-oss-120b`), SQLite (stdlib), React + Vite, `react-markdown` + `remark-gfm`.

**Spec:** `docs/superpowers/specs/2026-12-25-notes-feature-design.md`

## Global Constraints

- Free-tier only. Default model `openai/gpt-oss-120b`, read from `GROQ_MODEL` (env), reached **only** through `generation/llm.py::complete()`. No feature code calls the Groq client directly.
- No new dependencies (backend or frontend) — reuse `groq`, `diskcache`, stdlib `sqlite3`, `react-markdown`, `remark-gfm`.
- Notes are **reworded, not quoted**; **no citation chips**; **comprehensive** (every chapter with content is covered). No "the text does not cover…" refusal phrasing.
- Notes must **not** use the retriever's top-k `query()`. Use `retriever.get_chapter_chunks(book_id, chapter)` (returns all chunks for a chapter).
- Commits end with: `Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>`. Work on a new `notes` branch off `main`.

## Review Focus

- **Empty chapter (no chunks).** A chapter whose `get_chapter_chunks` returns `[]` must be skipped (no LLM call, no empty section), not crash. → Task 3.
- **One chapter's LLM call fails** (rate limit / timeout). The note must still render from the chapters that succeeded, with the failed chapter recorded in `warnings`; only an *all-chapters-failed* book raises. → Task 3.
- **Reduce returns malformed/empty JSON** for the glossary. Fall back to an empty `key_terms` list and still return a valid note. → Task 3.
- **Over-budget chapter** (chunks exceed the context budget). Context is truncated to a char budget before the call so it never overflows. → Task 3.
- **`GET /notes/{book_id}` before any generation** returns 404 so the frontend shows "Generate notes" rather than a broken view. → Task 4.

---

### Task 1: LLM choke-point (`complete`)

**Files:**
- Create: `backend/generation/llm.py`
- Test: `backend/tests/unit/test_llm.py`

**Interfaces:**
- Produces: `complete(messages: list[dict], *, model: str | None = None, temperature: float = 0.3, max_tokens: int = 1500) -> str` and `get_client() -> Groq | None`. Raises `RuntimeError` when no client is configured; retries once on an API exception, then re-raises. `model` defaults to `os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")`.

- [ ] **Step 1: Write the failing tests**

```python
def test_complete_returns_content(monkeypatch):
    fake = _FakeClient(reply="hello")          # .chat.completions.create -> obj.choices[0].message.content
    monkeypatch.setattr(llm, "get_client", lambda: fake)
    assert llm.complete([{"role": "user", "content": "hi"}]) == "hello"

def test_complete_raises_without_client(monkeypatch):
    monkeypatch.setattr(llm, "get_client", lambda: None)
    with pytest.raises(RuntimeError):
        llm.complete([{"role": "user", "content": "hi"}])

def test_complete_retries_once_then_succeeds(monkeypatch):
    fake = _FakeClient(fail_times=1, reply="ok")
    monkeypatch.setattr(llm, "get_client", lambda: fake)
    assert llm.complete([{"role": "user", "content": "hi"}]) == "ok"
    assert fake.calls == 2
```

- [ ] **Step 2: Run tests, verify they fail** — `pytest backend/tests/unit/test_llm.py -v` → FAIL (module/attr missing).
- [ ] **Step 3: Implement `backend/generation/llm.py`.** Module-level `_client` singleton built from `GROQ_API_KEY` (mirror `professor.py`). `complete` calls `get_client().chat.completions.create(model=..., messages=messages, temperature=..., max_tokens=...)` and returns `.choices[0].message.content`; wrap in a one-retry loop.
- [ ] **Step 4: Run tests, verify pass.**
- [ ] **Step 5: Commit** — `git add backend/generation/llm.py backend/tests/unit/test_llm.py && git commit`.

---

### Task 2: Notes persistence in `SQLiteStore`

**Files:**
- Modify: `backend/stores/sqlite_store.py`
- Test: `backend/tests/unit/test_notes_store.py`

**Interfaces:**
- Produces: `SQLiteStore.get_notes(book_id: str) -> dict | None`, `SQLiteStore.put_notes(book_id: str, payload: dict) -> None`. New table `notes(book_id TEXT PRIMARY KEY, payload TEXT NOT NULL, created_at REAL NOT NULL)`.

- [ ] **Step 1: Write the failing test**

```python
def test_put_then_get_notes(tmp_path):
    store = SQLiteStore(tmp_path / "s.sqlite3")
    assert store.get_notes("bk1") is None
    store.put_notes("bk1", {"title": "T", "sections": []})
    assert store.get_notes("bk1")["title"] == "T"
```

- [ ] **Step 2: Run, verify fail** — `pytest backend/tests/unit/test_notes_store.py -v`.
- [ ] **Step 3: Implement** — add the `notes` table to `_init_db`, and `get_notes`/`put_notes` mirroring `get_quiz`/`put_quiz` (JSON encode with `default=str`, upsert on conflict).
- [ ] **Step 4: Run, verify pass.**
- [ ] **Step 5: Commit.**

---

### Task 3: `NotesEngine` (map-reduce)

**Files:**
- Create: `backend/notes_engine.py`
- Test: `backend/tests/unit/test_notes_engine.py`

**Interfaces:**
- Consumes: `generation.llm.complete` (Task 1).
- Produces:
  - `NotesEngine.generate_section(book_title: str, chapter: int, chapter_title: str, chunks: list[dict]) -> str` — map; returns a Markdown section. Truncates `_format_chunks` to `max_chars=8000`.
  - `NotesEngine.synthesize(book_title: str, sections: list[dict]) -> tuple[str, list[dict]]` — reduce; returns `(hook, key_terms)` where `key_terms` is `[{"term","definition"}]`. Parses the model's JSON with the lenient parser; on failure returns `("", [])` for the glossary part but keeps any hook it can.
  - `NotesEngine.generate_notes(book: dict, chunk_fetcher: Callable[[int], list[dict]]) -> dict` — orchestrates. Returns the envelope:
    ```json
    {"book_id","title","hook","sections":[{"chapter","heading","markdown"}],
     "key_terms":[{"term","definition"}],"source_chapters":[...],"warnings":[...],"generated_at"}
    ```
    Skips chapters whose `chunk_fetcher` returns `[]`. Wraps each `generate_section` call in try/except: on failure, append a message to `warnings` and continue. Raises `RuntimeError` only if **no** chapter produced a section.

- [ ] **Step 1: Write the failing tests** (monkeypatch `notes_engine.complete`)

```python
def test_generate_notes_covers_all_chapters(monkeypatch):
    monkeypatch.setattr(ne, "complete", _scripted(section="## S\n- point", reduce='{"key_terms":[{"term":"Drift","definition":"d"}]}'))
    book = {"book_id":"b","book_summary":{"title":"T"},"chapters":[{"number":1,"title":"A"},{"number":2,"title":"B"}]}
    env = NotesEngine().generate_notes(book, lambda c: [{"text":"x","metadata":{}}])
    assert [s["chapter"] for s in env["sections"]] == [1, 2]
    assert env["key_terms"][0]["term"] == "Drift"

def test_empty_chapter_skipped(monkeypatch): ...   # chunk_fetcher returns [] for ch 2 -> only ch 1 in sections, no call for ch 2
def test_one_chapter_failure_records_warning(monkeypatch): ...  # complete raises on ch 2 -> ch 1 present, warnings non-empty
def test_all_chapters_fail_raises(monkeypatch): ...            # complete always raises -> RuntimeError
def test_malformed_reduce_json_yields_empty_glossary(monkeypatch): ...  # reduce returns "not json" -> key_terms == []
def test_oversized_chunks_are_truncated(monkeypatch): ...      # _format_chunks of huge input <= 8000 chars
```

- [ ] **Step 2: Run, verify fail.**
- [ ] **Step 3: Implement `NotesEngine`.** Reuse the `_format_chunks` and lenient-JSON patterns from `quiz_engine.py` (`_safe_json_load`, `_strip_fences` — import or copy the two helpers). Map prompt: "rewrite chapter {n} '{title}' of '{book}' into clean study notes in Markdown — cover every point in the SOURCE below, reword don't quote, bold key terms, keep code/tables verbatim, no 'not in the text' phrasing." Reduce prompt: "given these section headings + first lines, return JSON `{\"hook\": str, \"key_terms\": [{\"term\",\"definition\"}]}` — a one-line hook and the cross-cutting glossary." `title` = `book["book_summary"]["title"]`; `heading` = first `## ` line of the section or the chapter title.
- [ ] **Step 4: Run, verify pass.**
- [ ] **Step 5: Commit.**

---

### Task 4: Notes endpoints + singleton

**Files:**
- Modify: `backend/main.py`
- Test: `backend/tests/unit/test_notes_endpoints.py`

**Interfaces:**
- Consumes: `NotesEngine.generate_notes` (Task 3), `SQLiteStore.get_notes`/`put_notes` (Task 2), existing `ingestion.get_book`, `retriever.get_chapter_chunks`.
- Produces: `POST /notes/generate` body `{book_id}` → the envelope; `GET /notes/{book_id}` → the stored envelope or 404.

- [ ] **Step 1: Write the failing tests** (FastAPI `TestClient`, monkeypatch `main.notes_engine.generate_notes` and `main.ingestion.get_book`)

```python
def test_get_notes_404_before_generation(client): 
    assert client.get("/notes/nope").status_code == 404

def test_generate_then_get_roundtrips(client, monkeypatch):
    monkeypatch.setattr(main.ingestion, "get_book", lambda b: {"book_id":"b","book_summary":{"title":"T"},"chapters":[{"number":1,"title":"A"}]})
    monkeypatch.setattr(main.notes_engine, "generate_notes", lambda book, fetch: {"book_id":"b","title":"T","sections":[]})
    assert client.post("/notes/generate", json={"book_id":"b"}).json()["title"] == "T"
    assert client.get("/notes/b").json()["title"] == "T"

def test_generate_unknown_book_404(client, monkeypatch):
    monkeypatch.setattr(main.ingestion, "get_book", lambda b: None)
    assert client.post("/notes/generate", json={"book_id":"x"}).status_code == 404
```

- [ ] **Step 2: Run, verify fail.**
- [ ] **Step 3: Implement.** Add `from notes_engine import NotesEngine`, `notes_engine = NotesEngine()`, a `NotesRequest(BaseModel)` with `book_id`. `POST /notes/generate`: load book (404 if none); return `store.get_notes(book_id)` if present; else `env = notes_engine.generate_notes(book, lambda ch: retriever.get_chapter_chunks(book_id, ch))`, `store.put_notes(book_id, env)`, return `env`. `GET /notes/{book_id}`: return `store.get_notes` or `raise HTTPException(404)`.
- [ ] **Step 4: Run, verify pass; then full suite** `pytest backend/tests -q` to confirm no regressions.
- [ ] **Step 5: Commit.**

---

### Task 5: Frontend Notes view

**Files:**
- Create: `frontend/src/components/Prose.jsx` (extract from `ChatPanel.jsx`)
- Create: `frontend/src/components/NotesPanel.jsx`
- Modify: `frontend/src/components/ChatPanel.jsx` (import `Prose` instead of inline), `frontend/src/api.js`, `frontend/src/components/TabSwitcher.jsx`, `frontend/src/App.jsx`, `frontend/src/context/AppContext.jsx`
- Test: build + manual (no frontend test runner in this repo).

**Interfaces:**
- Consumes: `POST /notes/generate`, `GET /notes/{book_id}` (Task 4).
- Produces: a `Notes` tab rendering the envelope.

- [ ] **Step 1: Extract `Prose`.** Move `mdComponents` + the `Prose` component out of `ChatPanel.jsx` into `Prose.jsx` (`export default Prose`); import it back into `ChatPanel.jsx`. No behavior change.
- [ ] **Step 2: Add API calls** to `api.js`: `export const generateNotes = (payload) => jsonFetch('/notes/generate', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(payload)})` and `export const getNotes = (bookId) => jsonFetch('/notes/' + bookId)`.
- [ ] **Step 3: Add state + tab + route.** `AppContext` initial gains `notes: null`. `TabSwitcher` TABS gains `{ key: 'notes', label: 'Notes' }` after `chat`. `App.jsx` renders `{state.activeTab === 'notes' && <NotesPanel />}`.
- [ ] **Step 4: Build `NotesPanel.jsx`.** If no `state.book` → prompt to upload. On open, if `state.notes?.book_id !== state.book.book_id`, `getNotes(book_id)`; on 404 (catch) show a "Generate notes" button → `generateNotes({book_id})` with a "generating…" state, then `update({notes})`. Render `title`, `hook`, each `sections[].heading` + `<Prose>{markdown}</Prose>`, a Key Terms list, and a muted "synthesized from chapters … · reworded, not quoted" footer. Styling matches the current dark panels (reuse Tailwind classes from `ChatPanel`/`QuizPanel`).
- [ ] **Step 5: Verify** — `cd frontend && npm run build` succeeds; manual smoke: upload a book, open Notes, Generate, confirm sections render and a reload re-fetches from the store (instant).
- [ ] **Step 6: Commit.**

---

## Notes for the executor

- The generation-cache write-through (by `content_hash`) from the design doc is **deferred**: the SQLite store (keyed by `book_id`, and `book_id` is already content-hash-deduped at upload) already gives instant repeat views that survive reload. Add the cache only if a measured need appears.
- Backend runs with cwd `backend`; restart uvicorn after backend changes (no hot reload).

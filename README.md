# grasp

A free, source-grounded study assistant. Upload any document, ask questions, and get answers quoted straight from the text with citations (Retrieval-Augmented Generation). Then turn that same document into a study kit: notes, flashcards, a mind map, quizzes, and a gamified mastery hub. Group related documents into folders and study across all of them at once. Bring your own LLM: Groq, OpenAI, Anthropic, Gemini, or OpenRouter.

grasp has two surfaces:

1. **The front door** (an editorial RAG reader): ask whatever you want, and grasp answers only from the source, with the exact line it came from, or an honest "not in here."
2. **The study hub** ("Help me grasp"): a gamified space with real mastery mechanics (mastery percent plus XP and levels, no chapter locking) where flashcards, mind maps, notes, and quizzes live.

## Features

- **Ask anything, cited**: every answer quotes the source text and names the chapter and page. If the answer is not in the retrieved passages, grasp says so instead of inventing one.
- **Streaming chat**: answers stream token by token.
- **Flashcards**: chapter-aware question and answer cards generated from the text.
- **Mind maps**: concept nodes and labeled relationships laid out as a graph.
- **Notes**: structured chapter notes with hooks, sections, and key terms.
- **Quizzes**: 10-question exams scored on five quality dimensions, with pass, revise, or reject handling per question.
- **Folders (course packs)**: group several documents, chat across all of them with per-source citations, and build combined notes.
- **Bring your own model**: a Settings panel lets you pick a provider (Groq, OpenAI, Anthropic, Gemini, OpenRouter), choose a model, and store a key. With no key set, grasp falls back to the Groq key in your `.env` so it works out of the box.
- **Many formats**: PDF, DOCX, PPTX, HTML, Markdown, and plain text, parsed layout-aware and heading-aware.

## Stack

- **Backend**: FastAPI, ChromaDB (persistent), sentence-transformers (`all-MiniLM-L6-v2`), SQLite for sessions and generated artifacts, a single LLM choke-point that dispatches to any of five providers.
- **Frontend**: React 18, Vite, Tailwind CSS (dark theme), recharts.
- **Retrieval**: hybrid BM25 plus vector search with an optional cross-encoder rerank, section-bounded chunking, and citation enforcement.
- **Parsing**: Docling (layout and heading aware) with a PyMuPDF and plain-text fallback.

## Prerequisites

- Python 3.11 or newer (`>=3.11,<3.13`)
- Node 18 or newer
- [`uv`](https://docs.astral.sh/uv/) (`pip install uv`) manages the Python deps
- `make` is optional (every target maps to a plain `uv` command shown below)
- A free Groq API key from https://console.groq.com for the zero-config default, or a key for any other supported provider that you enter in Settings

## Setup

### 1. Backend

Dependencies live in `pyproject.toml` (pinned via `uv.lock`). From the project root:

```powershell
make install          # = uv sync --all-groups   (default + dev + eval)

Copy-Item backend\.env.example backend\.env
# Open backend\.env and paste a key into GROQ_API_KEY (or set a provider later in the app)
notepad backend\.env

make run              # = cd backend && uv run python main.py
```

The API starts at http://localhost:8000. The first run downloads the embedding model (about 90 MB, one time).

Other targets: `make test` (unit tests), `make eval` (RAG eval harness), `make lint` (ruff plus mypy). If you do not have `make`, run the `uv ...` command shown next to each target above.

### 2. Frontend

In a second terminal:

```powershell
cd frontend
npm install
npm run dev
```

Open http://localhost:5173.

## Choosing a model

grasp routes every LLM call through one place, so switching providers takes effect on the next call with no restart.

- **Zero config**: leave the Groq key in `backend/.env` and grasp uses it.
- **In the app**: click the gear in the header, pick a provider (Groq, OpenAI, Anthropic, Gemini, OpenRouter), choose or type a model, paste a key, and test the connection. The key is stored server-side and never sent back to the browser; the Settings panel only shows a masked tail.

## Using it on a document

### Through the UI (recommended)

1. Start both backend and frontend (above).
2. At http://localhost:5173, drop a file onto the upload zone.
3. Wait for parse, chunk, and embed to finish. A 600-page PDF takes about 30 seconds.
4. Ask questions on the front door and get cited answers, or click "Help me grasp" to enter the study hub for flashcards, a mind map, notes, and quizzes.
5. Create a folder to group several documents and study across all of them.

### Through the API directly (no UI)

```powershell
# 1. Upload a file
curl.exe -X POST http://localhost:8000/upload -F "file=@d:\path\to\your_book.pdf"

# The response includes a book_id. Use it below.

# 2. List ingested documents
curl.exe http://localhost:8000/books

# 3. Chat (chapter is optional)
curl.exe -X POST http://localhost:8000/chat `
  -H "Content-Type: application/json" `
  -d '{\"book_id\":\"PASTE_ID\",\"message\":\"Explain the main argument\",\"chapter\":1}'

# 4. Generate a quiz for chapter 2
curl.exe -X POST http://localhost:8000/quiz/generate `
  -H "Content-Type: application/json" `
  -d '{\"book_id\":\"PASTE_ID\",\"chapter\":2,\"count\":10}'
```

## Configuration

Set in `backend/.env`:

| Variable | Default | Purpose |
|---|---|---|
| `GROQ_API_KEY` | (optional) | Zero-config default provider key, free at console.groq.com. You can instead set any provider in the app's Settings. |
| `GROQ_MODEL` | `openai/gpt-oss-120b` | Default model when falling back to the env Groq config |
| `EMBEDDING_MODEL` | `all-MiniLM-L6-v2` | sentence-transformers model (runs locally, no API cost) |
| `CHROMA_PERSIST_DIR` | `./chroma_data` | Persistent vector store directory |
| `UPLOAD_DIR` | `./uploads` | Where uploaded files are saved |
| `STATE_DB_PATH` | `./chroma_data/app_state.sqlite3` | SQLite store for sessions, generated artifacts, folders, and LLM settings |

Provider settings chosen in the app are stored in SQLite and take precedence over the env config.

## API endpoints

| Method | Path | Body / params |
|---|---|---|
| `POST` | `/upload` | multipart file (PDF, DOCX, PPTX, HTML, MD, TXT) |
| `GET` | `/books` | list all ingested documents |
| `GET` | `/book/{book_id}` | one document's metadata |
| `DELETE` | `/book/{book_id}` | remove a document |
| `POST` | `/chat` | `{book_id, message, session_id?, chapter?}` |
| `POST` | `/chat/stream` | streaming version of `/chat` |
| `POST` | `/suggest-questions` | `{book_id, chapter?}` |
| `POST` | `/notes/generate`, `GET` `/notes/{book_id}` | structured chapter notes |
| `POST` | `/flashcards/generate`, `GET` `/flashcards/{book_id}/{chapter}` | flashcards |
| `POST` | `/mindmap/generate`, `GET` `/mindmap/{book_id}` | mind map graph |
| `POST` | `/quiz/generate`, `POST` `/quiz/check` | quiz generation and answer checking |
| `GET`/`POST`/`DELETE` | `/folders`, `/folders/{id}`, `/folders/{id}/members` | folders and membership |
| `POST` | `/folders/{id}/chat` | chat across every document in a folder |
| `POST`/`GET` | `/folders/{id}/notes` | combined folder notes |
| `GET`/`PUT`/`POST` | `/settings/llm`, `/settings/llm/test` | provider settings and connection test |

## How quiz generation works

1. **Concept extraction**: one LLM call digests chapter chunks and returns 8 to 12 concepts tagged with importance and cognitive demand.
2. **Question generation**: a second call drafts questions hitting a 25/40/35 conceptual, application, synthesis distribution.
3. **Quality audit**: every question is scored on five dimensions (concept importance, understanding depth, contextual specificity, discrimination power, cognitive demand match) with weights 0.25, 0.30, 0.20, 0.15, 0.10.
4. **Pass, revise, or reject**:
   - Aggregate at or above 4.0: pass.
   - 3.0 to 3.9: revise (up to two targeted rewrites, then regenerate).
   - Below 3.0: reject (one regeneration attempt from the same concept).

## Project layout

```
grasp/
  backend/
    main.py              FastAPI app and routes
    ingest.py            parsing, chunking, embedding, Chroma storage
    retriever.py         hybrid retrieval with optional rerank
    professor.py         RAG answer assembly and citation enforcement
    generation/
      llm.py             single LLM choke-point (resolve config, dispatch)
      providers.py       five-provider registry and adapters
    notes_engine.py      notes generation
    flashcards_engine.py flashcards generation
    mindmap_engine.py    mind map generation
    quiz_engine.py       quiz generation, revision, grading
    evaluator.py         five-dimension question quality auditor
    folder_notes.py      combined folder notes
    stores/sqlite_store.py  sessions, artifacts, folders, LLM settings
    .env.example         copy to .env and fill in a key
  frontend/
    src/
      App.jsx
      api.js
      context/AppContext.jsx
      lib/                pure logic (layout, masking, progress)
      components/
        Landing.jsx        the RAG front door
        Hub.jsx            the gamified study hub
        ChatPanel.jsx
        NotesPanel.jsx
        FlashcardsPanel.jsx
        MindmapPanel.jsx
        QuizPanel.jsx
        FolderView.jsx
        SettingsModal.jsx
  pyproject.toml
  README.md
```

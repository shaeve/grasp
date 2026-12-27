"""FastAPI app wiring ingest, retriever, professor, quiz_engine, evaluator."""
import os
import time
import uuid
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from dotenv import load_dotenv

from ingestion.service import IngestionServiceV2
from retrieval.service import RetrievalServiceV2
from professor import ProfessorService, GROQ_MODEL, SYSTEM_PROMPT_TEMPLATE
from quiz_engine import QuizEngine
from notes_engine import NotesEngine
from flashcards_engine import FlashcardsEngine
from mindmap_engine import MindmapEngine
from folder_notes import build_folder_notes
import generation.llm as llm
from generation.providers import list_providers
from evaluator import QuestionEvaluator
from stores.sqlite_store import SQLiteStore
from monitoring.logging import RequestIdMiddleware, configure_logging, get_logger
from app.settings import get_settings
from generation import streaming
from generation.cache import build_request_key, get_cache
from generation.citation_check import check_citations
from generation.prose import tidy_prose
from generation.confidence import build_refusal, confidence_from_chunks

load_dotenv()
configure_logging()
log = get_logger("api")

UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", "./uploads"))
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="Book Professor API", version="0.1.0")

app.add_middleware(RequestIdMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

ingestion = IngestionServiceV2()
# Phase 3: hybrid (vector + BM25 + RRF) with cross-encoder rerank, behind the
# same interface the Phase 1 Retriever exposed — /chat and /quiz/* are unchanged.
retriever = RetrievalServiceV2()
professor = ProfessorService()
quiz_engine = QuizEngine()
notes_engine = NotesEngine()
flashcards_engine = FlashcardsEngine()
mindmap_engine = MindmapEngine()
evaluator = QuestionEvaluator()

# Chat sessions + generated quizzes persist in SQLite (survives reload, multi-worker
# safe). Replaces the old process-local SESSIONS / QUIZZES dicts.
store = SQLiteStore()
settings = get_settings()
# Point the LLM choke-point at the persisted provider settings (falls back to
# the env Groq config when nothing is saved).
llm.set_settings_store(store)
# Observability (#7): record per-call events into the same store.
from monitoring import metrics  # noqa: E402

metrics.set_metrics_store(store)

# Disk-backed generation cache (#9). Keyed by book + feature + model + retrieval
# config + prompt text + normalised query — history is deliberately NOT in the
# key, so the cache is only consulted on a fresh turn (empty history); serving a
# history-blind answer mid-conversation would be wrong.
_gen_cache = get_cache() if settings.generation_cache_enabled else None
_RETRIEVAL_CFG = {
    "strategy": settings.retrieval_strategy,
    "rerank": settings.rerank_enabled,
    "rrf_k": settings.rrf_k,
    "fetch_per_branch": settings.fetch_per_branch,
    "rerank_pool": settings.rerank_pool,
    "final_k": settings.final_k,
    "rewrite": settings.query_rewriting_enabled,
    "hyde": settings.hyde_enabled,
    "embedding_model": settings.embedding_model,
    "k": 6,
}


def _cache_key(book: dict, message: str, feature: str = "chat") -> str:
    return build_request_key(
        book_content_hash=str(book.get("content_hash") or book.get("book_id", "")),
        feature=feature,
        model=GROQ_MODEL,
        retrieval_config=_RETRIEVAL_CFG,
        system_prompt=SYSTEM_PROMPT_TEMPLATE,
        query=message,
    )


def _cacheable(answer: str | None) -> bool:
    """Don't cache empty answers or the bracketed error/no-key fallbacks."""
    return bool(answer) and not str(answer).startswith("[")


def _confidence_gate(chunks: list) -> tuple[float, dict | None]:
    """Compute retrieval confidence (#11); return (confidence, refusal_or_None).

    Runs pre-generation on the RRF-scored chunks, so /chat and /chat/stream gate
    identically before spending an LLM call. A refusal dict means: do not call
    the model, return this payload instead.
    """
    confidence = confidence_from_chunks(chunks, settings.rrf_k)
    if settings.refusal_enabled and confidence < settings.min_confidence:
        return confidence, build_refusal(confidence, chunks)
    return confidence, None


def _enforce_citations(answer_text: str, chunks: list) -> tuple[str, str | None]:
    """Run citation enforcement (#10); return (final_answer, citation_warning).

    Shared by /chat and /chat/stream. On /chat the failed span is de-quoted in
    place; streaming can only warn (a token already sent cannot be retracted),
    so it reuses the returned warning without the rewrite.
    """
    if not settings.citation_check_enabled or not answer_text:
        return tidy_prose(answer_text), None
    result = check_citations(
        answer_text,
        chunks,
        threshold=settings.citation_threshold,
        on_failure=settings.citation_on_failure,
    )
    # tidy_prose runs AFTER verification so quote-checking sees the model's raw text.
    return tidy_prose(result.answer), result.citation_warning


class ChatRequest(BaseModel):
    book_id: str
    message: str
    session_id: Optional[str] = None
    chapter: Optional[int] = None


class QuizRequest(BaseModel):
    book_id: str
    chapter: int
    count: int = 10


class QuizCheckRequest(BaseModel):
    quiz_id: str
    question_id: int
    student_answer: str


class SuggestRequest(BaseModel):
    book_id: str
    chapter: Optional[int] = None


class NotesRequest(BaseModel):
    book_id: str
    force: bool = False


class FlashcardsRequest(BaseModel):
    book_id: str
    chapter: int
    count: int = 12
    force: bool = False


class MindmapRequest(BaseModel):
    book_id: str
    force: bool = False


class FolderCreate(BaseModel):
    name: str


class FolderMember(BaseModel):
    book_id: str


class FolderChatRequest(BaseModel):
    message: str


class FolderNotesRequest(BaseModel):
    force: bool = False


class TestedChapter(BaseModel):
    number: int
    title: str
    mastery: int


class StudyPlanRequest(BaseModel):
    book_title: str
    grasp: int
    level: int
    xp: int = 0
    chapters_tested: int
    total_chapters: int
    notes_generated: bool = False
    flashcards_decks: int = 0
    tested_chapters: list[TestedChapter] = []


@app.get("/")
def root():
    return {"name": "Book Professor API", "status": "ok"}


@app.post("/upload")
async def upload(file: UploadFile = File(...)):
    suffix = Path(file.filename).suffix.lower()
    if suffix in {".doc", ".ppt"}:
        raise HTTPException(
            400, "Please convert this file to .docx or .pptx and re-upload."
        )
    if suffix not in {".pdf", ".docx", ".txt", ".pptx"}:
        raise HTTPException(400, f"Unsupported file type: {suffix}")
    file_id = uuid.uuid4().hex[:12]
    target = UPLOAD_DIR / f"{file_id}{suffix}"
    target.write_bytes(await file.read())
    log.info("upload.received", filename=file.filename, suffix=suffix)
    try:
        meta = ingestion.ingest(str(target), original_name=file.filename)
        log.info("upload.ingested", book_id=meta.get("book_id"), chunks=meta.get("chunk_count"))
        return meta
    except Exception as e:
        log.info("upload.failed", error=str(e))
        raise HTTPException(500, f"Ingestion failed: {e}")


@app.get("/books")
def list_books():
    return {"books": ingestion.list_books()}


@app.get("/book/{book_id}")
def get_book(book_id: str):
    meta = ingestion.get_book(book_id)
    if not meta:
        raise HTTPException(404, "Book not found")
    return meta


@app.delete("/book/{book_id}")
def delete_book(book_id: str):
    if ingestion.get_book(book_id) is None:
        raise HTTPException(404, "Book not found")
    ingestion.delete_book(book_id)
    store.delete_notes(book_id)
    store.delete_quizzes_for_book(book_id)
    store.delete_flashcards_for_book(book_id)
    store.delete_mindmap_for_book(book_id)
    store.remove_book_from_all_folders(book_id)
    log.info("book.deleted", book_id=book_id)
    return {"deleted": book_id}


@app.post("/chat")
def chat(req: ChatRequest):
    book = ingestion.get_book(req.book_id)
    if not book:
        raise HTTPException(404, "Book not found")
    chunks = retriever.query(
        book_id=req.book_id,
        query=req.message,
        k=6,
        chapter=req.chapter,
    )
    session_id = req.session_id or uuid.uuid4().hex[:12]

    # Confidence gate (#11): refuse before spending an LLM call if retrieval is weak.
    confidence, refusal = _confidence_gate(chunks)
    if refusal is not None:
        log.info("chat.refused", session_id=session_id, confidence=confidence)
        return {**refusal, "session_id": session_id}

    history = store.get_session(session_id)

    # Cache (#9): consult only on a fresh turn (see _gen_cache note). A hit skips
    # the LLM call entirely.
    cache_k = None
    if _gen_cache is not None and not history:
        cache_k = _cache_key(book, req.message)
        cached = _gen_cache.get(cache_k)
        if cached is not None:
            log.info("chat.cache", hit=True, session_id=session_id)
            return {**cached, "session_id": session_id}
        log.info("chat.cache", hit=False, session_id=session_id)

    answer_text, citations, new_history = professor.answer(
        book_summary=book["book_summary"],
        chunks=chunks,
        question=req.message,
        history=history,
    )
    final_answer, citation_warning = _enforce_citations(answer_text, chunks)
    # Reflect the enforced answer in stored history so the conversation matches
    # what the user actually saw.
    if new_history and new_history[-1].get("role") == "assistant":
        new_history[-1]["content"] = final_answer
    store.put_session(session_id, new_history)
    if citation_warning:
        log.info("chat.citation_warning", session_id=session_id, warning=citation_warning)

    payload = {
        "answer": final_answer,
        "citations": citations,
        "citation_warning": citation_warning,
        "confidence": confidence,
        "refused": False,
    }
    if cache_k is not None and _gen_cache is not None and _cacheable(final_answer):
        _gen_cache.set(cache_k, payload)
    return {**payload, "session_id": session_id}


@app.post("/chat/stream")
def chat_stream(req: ChatRequest):
    """Streaming twin of /chat (SSE). Reuses the same retrieval + confidence gate
    + citation path; token frames then a final frame with citations/confidence.

    Citation enforcement is warn-only here (a streamed token cannot be
    retracted), so the final frame carries `citation_warning` without rewriting.
    """
    t0 = time.perf_counter()
    book = ingestion.get_book(req.book_id)
    if not book:
        raise HTTPException(404, "Book not found")
    chunks = retriever.query(
        book_id=req.book_id,
        query=req.message,
        k=6,
        chapter=req.chapter,
    )
    session_id = req.session_id or uuid.uuid4().hex[:12]
    confidence, refusal = _confidence_gate(chunks)

    history: list = []
    user_turn = ""
    system_prompt = ""
    messages: list = []
    citations: list = []
    cache_k = None
    cached = None
    if refusal is None:
        history = store.get_session(session_id)
        if _gen_cache is not None and not history:
            cache_k = _cache_key(book, req.message)
            cached = _gen_cache.get(cache_k)
        if cached is None:
            system_prompt, messages, user_turn = professor.assemble_context(
                book["book_summary"], chunks, req.message, history
            )
            citations = professor.build_citations(chunks)

    def event_stream():
        if refusal is not None:
            log.info("chat_stream.refused", session_id=session_id, confidence=confidence)
            yield streaming.refusal_frame({**refusal, "session_id": session_id})
            return

        # Cache hit: replay the stored answer as a stream (#9) — no LLM call.
        if cached is not None:
            log.info(
                "chat_stream.cache",
                hit=True,
                session_id=session_id,
                ttft_ms=round((time.perf_counter() - t0) * 1000, 1),
            )
            yield from streaming.replay_frames(
                cached.get("answer") or "",
                citations=cached.get("citations", []),
                confidence=cached.get("confidence", confidence),
                citation_warning=cached.get("citation_warning"),
                tokens_per_sec=settings.cache_replay_tokens_per_sec,
            )
            return
        log.info("chat_stream.cache", hit=False, session_id=session_id)

        captured: dict = {}
        logged_ttft = False

        def timed_tokens():
            nonlocal logged_ttft
            for tok in professor.stream_tokens(system_prompt, messages):
                if not logged_ttft:
                    log.info(
                        "chat_stream.ttft",
                        session_id=session_id,
                        ttft_ms=round((time.perf_counter() - t0) * 1000, 1),
                    )
                    logged_ttft = True
                yield tok

        def checker(full: str):
            warning = _enforce_citations(full, chunks)[1]  # warn-only for streaming
            # Store the tidied answer for history + cache so replays match what
            # the final frame showed; verification above ran on the raw text.
            captured["answer"] = tidy_prose(full)
            captured["citation_warning"] = warning
            return warning

        yield from streaming.stream_frames(
            timed_tokens(),
            citations=citations,
            confidence=confidence,
            citation_checker=checker,
            finalizer=tidy_prose,
        )

        full_answer = captured.get("answer", "")
        new_history = list(history) + [
            {"role": "user", "content": user_turn},
            {"role": "assistant", "content": full_answer},
        ]
        store.put_session(session_id, new_history)
        if cache_k is not None and _gen_cache is not None and _cacheable(full_answer):
            _gen_cache.set(
                cache_k,
                {
                    "answer": full_answer,
                    "citations": citations,
                    "citation_warning": captured.get("citation_warning"),
                    "confidence": confidence,
                    "refused": False,
                },
            )

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"X-Session-Id": session_id, "Cache-Control": "no-cache"},
    )


@app.post("/quiz/generate")
def generate_quiz(req: QuizRequest):
    book = ingestion.get_book(req.book_id)
    if not book:
        raise HTTPException(404, "Book not found")

    chunks = retriever.get_chapter_chunks(req.book_id, req.chapter)
    if not chunks:
        raise HTTPException(404, f"No content found for Chapter {req.chapter}")

    chapter_title = next(
        (c["title"] for c in book["chapters"] if c["number"] == req.chapter),
        f"Chapter {req.chapter}",
    )
    book_title = book["book_summary"]["title"]

    concept_map = quiz_engine.extract_concepts(
        book_title=book_title, chapter=req.chapter, chunks=chunks
    )
    questions = quiz_engine.generate_questions(
        book_title=book_title,
        chapter=req.chapter,
        concept_map=concept_map,
        chunks=chunks,
        count=req.count,
    )
    if not questions:
        raise HTTPException(500, "Question generation failed (empty result).")

    final_questions, evaluation_report = evaluator.evaluate_and_filter(
        questions=questions,
        chunks=chunks,
        book_title=book_title,
        chapter=req.chapter,
        chapter_title=chapter_title,
        domain=book["book_summary"].get("domain", ""),
        concept_map=concept_map,
        regen_callback=lambda concept: quiz_engine.regenerate_one(
            book_title=book_title,
            chapter=req.chapter,
            concept=concept,
            chunks=chunks,
        ),
        re_retrieve_callback=lambda qtext, missing: retriever.query(
            book_id=req.book_id,
            query=f"{qtext}\n\nAlso retrieve context covering: {missing}",
            k=10,
            chapter=req.chapter,
        ),
    )

    type_counts = {"conceptual": 0, "application": 0, "synthesis": 0}
    for q in final_questions:
        t = q.get("type", "conceptual")
        type_counts[t] = type_counts.get(t, 0) + 1

    quiz_id = uuid.uuid4().hex[:12]
    result = {
        "quiz_id": quiz_id,
        "book_id": req.book_id,
        "chapter": req.chapter,
        "chapter_title": chapter_title,
        "questions": final_questions,
        "type_breakdown": type_counts,
        "evaluation_report": evaluation_report,
        "concept_map": concept_map,
    }
    store.put_quiz(quiz_id, result)
    return result


@app.post("/quiz/check")
def check_answer(req: QuizCheckRequest):
    quiz = store.get_quiz(req.quiz_id)
    if not quiz:
        raise HTTPException(404, "Quiz not found")
    question = next(
        (q for q in quiz["questions"] if q["question_id"] == req.question_id),
        None,
    )
    if not question:
        raise HTTPException(404, "Question not found")
    verdict, explanation = quiz_engine.grade_answer(
        question=question, student_answer=req.student_answer
    )
    return {
        "verdict": verdict,
        "explanation": explanation,
        "model_answer": question.get("model_answer", ""),
        "chapter_ref": question.get("source_section", ""),
    }


@app.post("/suggest-questions")
def suggest(req: SuggestRequest):
    book = ingestion.get_book(req.book_id)
    if not book:
        raise HTTPException(404, "Book not found")
    if req.chapter:
        chunks = retriever.get_chapter_chunks(req.book_id, req.chapter)
    else:
        chunks = retriever.sample_chunks(req.book_id, 5)
    suggestions = professor.suggest_starters(
        book_summary=book["book_summary"], chunks=chunks, chapter=req.chapter
    )
    return {"suggestions": suggestions}


@app.post("/notes/generate")
def generate_notes(req: NotesRequest):
    """Generate (or return the stored) comprehensive study notes for a book.

    Notes read every chunk of every chapter (not retrieval top-k) and synthesize
    them, so this is a longer, multi-call request than /chat.
    """
    book = ingestion.get_book(req.book_id)
    if not book:
        raise HTTPException(404, "Book not found")
    existing = store.get_notes(req.book_id)
    if existing is not None and not req.force:
        log.info("notes.cache", hit=True, book_id=req.book_id)
        return existing
    log.info("notes.generate", book_id=req.book_id)
    envelope = notes_engine.generate_notes(
        book, lambda ch: retriever.get_chapter_chunks(req.book_id, ch)
    )
    store.put_notes(req.book_id, envelope)
    return envelope


@app.get("/notes/{book_id}")
def get_notes(book_id: str):
    notes = store.get_notes(book_id)
    if notes is None:
        raise HTTPException(404, "No notes generated for this book yet")
    return notes


@app.post("/flashcards/generate")
def generate_flashcards(req: FlashcardsRequest):
    """Generate (or return the stored) flashcard deck for one chapter."""
    book = ingestion.get_book(req.book_id)
    if not book:
        raise HTTPException(404, "Book not found")
    existing = store.get_flashcards(req.book_id, req.chapter)
    chapter_title = next(
        (c["title"] for c in book["chapters"] if c["number"] == req.chapter),
        f"Chapter {req.chapter}",
    )
    if existing is not None and not req.force:
        log.info("flashcards.cache", hit=True, book_id=req.book_id, chapter=req.chapter)
        return {
            "book_id": req.book_id,
            "chapter": req.chapter,
            "chapter_title": chapter_title,
            "cards": existing,
        }
    log.info("flashcards.generate", book_id=req.book_id, chapter=req.chapter)
    chunks = retriever.get_chapter_chunks(req.book_id, req.chapter)
    cards = flashcards_engine.generate(
        book_title=book["book_summary"]["title"],
        chapter=req.chapter,
        chapter_title=chapter_title,
        chunks=chunks,
        count=req.count,
    )
    store.put_flashcards(req.book_id, req.chapter, cards)
    return {
        "book_id": req.book_id,
        "chapter": req.chapter,
        "chapter_title": chapter_title,
        "cards": cards,
    }


@app.get("/flashcards/{book_id}/{chapter}")
def get_flashcards(book_id: str, chapter: int):
    cards = store.get_flashcards(book_id, chapter)
    if cards is None:
        raise HTTPException(404, "No flashcards generated for this chapter yet")
    return {"book_id": book_id, "chapter": chapter, "cards": cards}


@app.post("/mindmap/generate")
def generate_mindmap(req: MindmapRequest):
    """Generate (or return the stored) whole-source concept map."""
    book = ingestion.get_book(req.book_id)
    if not book:
        raise HTTPException(404, "Book not found")
    existing = store.get_mindmap(req.book_id)
    if existing is not None and not req.force:
        log.info("mindmap.cache", hit=True, book_id=req.book_id)
        return existing
    log.info("mindmap.generate", book_id=req.book_id)
    graph = mindmap_engine.generate(
        book, lambda ch: retriever.get_chapter_chunks(req.book_id, ch)
    )
    store.put_mindmap(req.book_id, graph)
    return graph


@app.get("/mindmap/{book_id}")
def get_mindmap(book_id: str):
    graph = store.get_mindmap(book_id)
    if graph is None:
        raise HTTPException(404, "No mindmap generated for this book yet")
    return graph


# ---- folders / course-packs ------------------------------------------------
def _enrich_folder(folder: dict) -> dict:
    """Attach member source summaries to a folder dict (missing books skipped)."""
    members = []
    for bid in folder.get("book_ids", []):
        book = ingestion.get_book(bid)
        if book:
            members.append({"book_id": bid, "book_summary": book.get("book_summary", {})})
    return {**folder, "members": members}


@app.post("/folders")
def create_folder(req: FolderCreate):
    folder = store.create_folder(req.name)
    log.info("folder.created", folder_id=folder["id"])
    return {**folder, "book_ids": [], "members": []}


@app.get("/folders")
def list_folders():
    return [_enrich_folder(f) for f in store.list_folders()]


@app.get("/folders/{folder_id}")
def get_folder(folder_id: str):
    folder = store.get_folder(folder_id)
    if folder is None:
        raise HTTPException(404, "Folder not found")
    return _enrich_folder(folder)


@app.post("/folders/{folder_id}/members")
def add_folder_member(folder_id: str, req: FolderMember):
    if store.get_folder(folder_id) is None:
        raise HTTPException(404, "Folder not found")
    if ingestion.get_book(req.book_id) is None:
        raise HTTPException(404, "Book not found")
    store.add_folder_member(folder_id, req.book_id)
    return _enrich_folder(store.get_folder(folder_id))


@app.delete("/folders/{folder_id}/members/{book_id}")
def remove_folder_member(folder_id: str, book_id: str):
    if store.get_folder(folder_id) is None:
        raise HTTPException(404, "Folder not found")
    store.remove_folder_member(folder_id, book_id)
    return _enrich_folder(store.get_folder(folder_id))


@app.delete("/folders/{folder_id}")
def delete_folder(folder_id: str):
    if store.get_folder(folder_id) is None:
        raise HTTPException(404, "Folder not found")
    store.delete_folder(folder_id)
    log.info("folder.deleted", folder_id=folder_id)
    return {"deleted": folder_id}


# ---- LLM provider settings -------------------------------------------------
# A short curated model list per provider; the UI's free-text field covers any
# model not listed here.
CURATED_MODELS = {
    "groq": ["openai/gpt-oss-120b", "llama-3.3-70b-versatile"],
    "openrouter": ["openai/gpt-4o", "anthropic/claude-3.5-sonnet", "google/gemini-2.0-flash-001"],
    "openai": ["gpt-4o", "gpt-4o-mini"],
    "anthropic": ["claude-sonnet-4.5", "claude-opus-4.1", "claude-3.5-haiku"],
    "gemini": ["gemini-2.0-flash", "gemini-1.5-pro"],
}


class SettingsBody(BaseModel):
    provider: str
    model: str
    api_key: str | None = None
    base_url: str | None = None


def _mask(key: str) -> str:
    return "…" + key[-4:] if key else ""


def _settings_view() -> dict:
    """Current settings for the UI — never the raw key."""
    row = store.get_llm_settings() or llm.resolve_llm_config()
    key = row.get("api_key", "")
    return {
        "provider": row.get("provider", "groq"),
        "model": row.get("model", ""),
        "base_url": row.get("base_url"),
        "key_set": bool(key),
        "key_masked": _mask(key),
        "providers": list_providers(),
        "models": CURATED_MODELS,
    }


@app.get("/settings/llm")
def get_llm_settings():
    return _settings_view()


@app.put("/settings/llm")
def put_llm_settings(body: SettingsBody):
    # An omitted/blank api_key keeps the stored key (write-only field).
    existing = store.get_llm_settings()
    api_key = body.api_key if body.api_key else (existing or {}).get("api_key", "")
    store.put_llm_settings(body.provider, body.model, api_key, body.base_url)
    log.info("settings.llm.updated", provider=body.provider, model=body.model)
    return _settings_view()


@app.post("/settings/llm/test")
def test_llm_settings(body: SettingsBody):
    """Run one tiny completion with the given (or stored) config."""
    existing = store.get_llm_settings() or {}
    cfg = {
        "provider": body.provider,
        "model": body.model,
        "api_key": body.api_key or existing.get("api_key", ""),
        "base_url": body.base_url if body.base_url is not None else existing.get("base_url"),
    }
    try:
        llm.complete_once(cfg, [{"role": "user", "content": "ping"}], max_tokens=5)
        return {"ok": True}
    except Exception as e:  # noqa: BLE001 - report any failure to the UI
        return {"ok": False, "error": str(e)}


# ---- observability (#7): read-only telemetry ------------------------------
@app.get("/observability/summary")
def observability_summary():
    """Aggregate rollups over recorded events, plus live cache stats."""
    summary = store.get_event_summary()
    cache = get_cache()
    summary["cache"] = {
        "hits": cache.hits,
        "misses": cache.misses,
        "hit_rate": cache.hit_rate,
    }
    return summary


@app.get("/observability/events")
def observability_events(limit: int = 100):
    """Most recent events (newest first); `limit` clamped to [1, 500]."""
    limit = max(1, min(500, limit))
    return {"events": store.list_events(limit)}


@app.post("/folders/{folder_id}/chat")
def folder_chat(folder_id: str, req: FolderChatRequest):
    """Answer a question across every source in the folder, cited by source."""
    folder = store.get_folder(folder_id)
    if folder is None:
        raise HTTPException(404, "Folder not found")
    book_ids = folder["book_ids"]
    if not book_ids:
        return {
            "answer": "This folder has no sources yet. Add a source to ask across it.",
            "citations": [],
            "confidence": 0.0,
        }
    chunks = retriever.query_folder(book_ids, req.message, k=8)
    confidence, _ = _confidence_gate(chunks)
    answer_text, citations, _hist = professor.answer(
        book_summary={"title": folder["name"], "domain": ""},
        chunks=chunks,
        question=req.message,
        history=[],
    )
    final_answer, citation_warning = _enforce_citations(answer_text, chunks)
    log.info("folder.chat", folder_id=folder_id, sources=len(book_ids))
    return {
        "answer": final_answer,
        "citations": citations,
        "citation_warning": citation_warning,
        "confidence": confidence,
    }


@app.post("/folders/{folder_id}/notes/generate")
def generate_folder_notes(folder_id: str, req: FolderNotesRequest = FolderNotesRequest()):
    """Generate (or return the stored) folder study doc synthesized per source."""
    folder = store.get_folder(folder_id)
    if folder is None:
        raise HTTPException(404, "Folder not found")
    existing = store.get_folder_notes(folder_id)
    if existing is not None and not req.force:
        log.info("folder.notes.cache", hit=True, folder_id=folder_id)
        return existing
    books = [b for b in (ingestion.get_book(bid) for bid in folder["book_ids"]) if b]
    log.info("folder.notes.generate", folder_id=folder_id, sources=len(books))
    notes = build_folder_notes(
        folder["name"],
        books,
        lambda book: notes_engine.generate_notes(
            book, lambda ch: retriever.get_chapter_chunks(book["book_id"], ch)
        ),
    )
    store.put_folder_notes(folder_id, notes)
    return notes


@app.get("/folders/{folder_id}/notes")
def get_folder_notes(folder_id: str):
    notes = store.get_folder_notes(folder_id)
    if notes is None:
        raise HTTPException(404, "No folder notes generated yet")
    return notes


@app.post("/report/study-plan")
def study_plan(req: StudyPlanRequest):
    """Write a short, personalized study-plan paragraph grounded strictly in
    the report numbers the frontend computed. No retrieval and no book
    content: the numbers and chapter titles are all the model gets, so it
    cannot fabricate facts about the book.
    """
    system = (
        "You are a study coach. Use ONLY the numbers given below. Do not "
        "invent facts, and do not mention any chapter that is not listed. "
        "Reply in 2 to 4 sentences, encouraging and specific. Name the "
        "weakest listed chapters to revise. Do not use em dashes or en dashes."
    )
    lines = [
        f"Book: {req.book_title}",
        f"Overall grasp: {req.grasp}% (level {req.level}, {req.xp} XP)",
        f"Chapters tested: {req.chapters_tested} of {req.total_chapters}",
        f"Study notes generated: {'yes' if req.notes_generated else 'no'}",
        f"Flashcard decks reviewed: {req.flashcards_decks}",
    ]
    if req.tested_chapters:
        lines.append("Tested chapters and mastery:")
        for c in req.tested_chapters:
            lines.append(f"- Chapter {c.number} ({c.title}): {c.mastery}%")
    else:
        lines.append("No chapters have been quizzed yet.")
    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": "\n".join(lines)},
    ]
    log.info("report.study_plan", book=req.book_title, tested=req.chapters_tested)
    try:
        plan = llm.complete(messages, max_tokens=300).strip()
    except Exception:
        raise HTTPException(502, "Could not generate a study plan right now.")
    return {"plan": plan}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)

"""RAG evaluation harness — the baseline every later phase is judged against.

Ingests one book, runs the `/chat` retrieval+answer path for each labelled
question, and reports Recall@5 (gold evidence-phrase chunk hit) and a
faithfulness proxy (does the answer contain a non-quoted claim?). It also
records the parser used and the average chunks-per-doc so Phase 1 (Docling)
can be compared against the legacy pipeline. Results are written to
backend/tests/eval/runs/<timestamp>.json.

Run:  make eval            (= cd backend && uv run python tests/eval/run.py)
Override the book/questions: EVAL_BOOK=... EVAL_QUESTIONS=... python tests/eval/run.py
"""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
BACKEND = HERE.parents[1]
SAMPLE_DIR = HERE / "datasets" / "sample_book"
RUNS_DIR = HERE / "runs"

DEFAULT_BOOK = SAMPLE_DIR / "the_veltrine_handbook.docx"
DEFAULT_QUESTIONS = SAMPLE_DIR / "questions.jsonl"
TOP_K = 5


def load_questions(path: Path) -> list[dict[str, Any]]:
    lines = path.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def main() -> int:
    # Put backend/ on the path so the flat modules import, and DROP the script's
    # own dir (tests/eval) from sys.path: it holds a `datasets/` folder that
    # would otherwise shadow the HuggingFace `datasets` package that
    # sentence-transformers imports.
    sys.path[:] = [p for p in sys.path if Path(p).resolve() != HERE]
    if str(BACKEND) not in sys.path:
        sys.path.insert(0, str(BACKEND))

    from ingest import IngestionService as Ingestion  # legacy; Commit 10 -> V2
    from professor import ProfessorService
    from retriever import Retriever
    from tests.eval import eval_metrics

    book_path = Path(os.getenv("EVAL_BOOK", str(DEFAULT_BOOK)))
    questions_path = Path(os.getenv("EVAL_QUESTIONS", str(DEFAULT_QUESTIONS)))
    if not book_path.exists():
        print(f"[eval] book not found: {book_path}")
        print("[eval] see datasets/sample_book/README.md to add a book.")
        return 1

    questions = load_questions(questions_path)
    print(f"[eval] ingesting {book_path.name} ...")
    ingestion = Ingestion()
    meta = ingestion.ingest(str(book_path), original_name=book_path.name)
    book_id = meta["book_id"]
    parser = meta.get("parser", "legacy")
    chunk_count = meta.get("chunk_count", 0)
    print(f"[eval] parser={parser} book_id={book_id} chunks={chunk_count}")

    retriever = Retriever()
    professor = ProfessorService()

    per_question: list[dict[str, Any]] = []
    for q in questions:
        chunks = retriever.query(book_id=book_id, query=q["question"], k=TOP_K)
        texts = [c["text"] for c in chunks]
        recall = eval_metrics.recall_at_k(texts, q["evidence"])

        faithfulness: dict[str, Any] | None
        try:
            answer_text, _citations, _hist = professor.answer(
                book_summary=meta["book_summary"],
                chunks=chunks,
                question=q["question"],
                history=[],
            )
        except Exception as exc:  # keep the harness running on API hiccups
            answer_text = f"[error: {exc}]"
        if answer_text.startswith("["):  # error / no-key sentinel -> skip faithfulness
            faithfulness = None
        else:
            faithfulness = eval_metrics.faithfulness_proxy(answer_text, texts)

        per_question.append(
            {
                "id": q["id"],
                "question": q["question"],
                "evidence": q["evidence"],
                "recall_at_5": recall,
                "retrieved_chunk_ids": [c.get("id") for c in chunks],
                "answer": answer_text,
                "faithfulness": faithfulness,
            }
        )

    agg = eval_metrics.aggregate(per_question)
    result = {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "book": book_path.name,
        "parser": parser,
        "embedding_model": os.getenv("EMBEDDING_MODEL", "all-MiniLM-L6-v2"),
        "top_k": TOP_K,
        "avg_chunks_per_doc": chunk_count,
        "metrics": agg,
        "per_question": per_question,
    }

    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%dT%H%M%S")
    out = RUNS_DIR / f"{stamp}.json"
    out.write_text(json.dumps(result, indent=2), encoding="utf-8")

    print("=" * 56)
    print(f"  parser              : {parser}")
    print(f"  avg chunks / doc    : {chunk_count}")
    print(f"  questions           : {agg['n']} (answered {agg['answered']})")
    print(f"  Recall@5            : {agg['recall_at_5']}")
    print(f"  faithfulness proxy  : {agg['faithfulness_proxy']}  "
          f"(avg grounded ratio {agg['avg_grounded_ratio']})")
    print(f"  saved               : {out.relative_to(BACKEND)}")
    print("=" * 56)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

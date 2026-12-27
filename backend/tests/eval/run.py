"""RAG evaluation harness — the baseline every later phase is judged against.

Ingests one book (in an isolated, throwaway Chroma store so each run is fresh
and the user's real index is never touched), runs the `/chat` retrieval+answer
path for each labelled question, and reports Recall@5 (gold evidence-phrase
chunk hit), a faithfulness proxy (non-quoted-claim detection), avg chunks/doc,
avg chunk tokens and per-query latency. Writes a per-run JSON
(`runs/<ts>.json`) and appends a sweep row (`runs/sweeps/<ts>.csv`).

Run:    make eval
Sweep:  python tests/eval/run.py --chunking semantic --target-tokens 512 \
            --overlap 64 --min-tokens 128 --sweep-csv runs/sweeps/sweep.csv
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
BACKEND = HERE.parents[1]
SAMPLE_DIR = HERE / "datasets" / "sample_book"
RUNS_DIR = HERE / "runs"
SWEEPS_DIR = RUNS_DIR / "sweeps"

DEFAULT_BOOK = SAMPLE_DIR / "the_veltrine_handbook.docx"
DEFAULT_QUESTIONS = SAMPLE_DIR / "questions.jsonl"
TOP_K = 5

CSV_FIELDS = [
    "timestamp", "git_sha", "dataset_version", "chunking_strategy", "target_tokens",
    "overlap", "min_tokens", "avg_chunks_per_doc", "avg_chunk_tokens", "recall_at_5",
    "faithfulness_proxy", "latency_ms",
]


def dataset_version(questions_path: Path) -> str:
    vfile = questions_path.parent / "VERSION"
    return vfile.read_text(encoding="utf-8").strip() if vfile.exists() else "v1"


def load_thresholds(path: str | Path) -> dict[str, Any]:
    """Load the quality-floor file, e.g. {"min_recall_at_5": 0.8}."""
    return json.loads(Path(path).read_text(encoding="utf-8"))


def check_thresholds(agg: dict[str, Any], thresholds: dict[str, Any]) -> list[str]:
    """Return a list of breach messages (empty = pass).

    Each `min_<metric>` floor is compared against `agg[<metric>]`. A metric that
    is absent or None (e.g. faithfulness in --no-llm mode) is never a failure.
    """
    failures: list[str] = []
    for key, floor in thresholds.items():
        if not key.startswith("min_"):
            continue
        metric = key[len("min_"):]
        actual = agg.get(metric)
        if actual is None:
            continue
        if actual < floor:
            failures.append(f"{metric}: {actual} < floor {floor}")
    return failures


def load_questions(path: Path) -> list[dict[str, Any]]:
    lines = path.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def _git_sha() -> str:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=BACKEND, capture_output=True, text=True, check=True,
        )
        return out.stdout.strip() or "unknown"
    except Exception:
        return "unknown"


def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="AskTheBook RAG eval harness")
    p.add_argument("--chunking", choices=["fixed", "semantic"], default="semantic")
    p.add_argument("--target-tokens", type=int, default=512)
    p.add_argument("--overlap", type=int, default=64)
    p.add_argument("--min-tokens", type=int, default=128)
    p.add_argument("--sweep-csv", default=None, help="append the row to this CSV")
    p.add_argument("--no-llm", action="store_true",
                   help="retrieval-only: skip every LLM call (deterministic, no API key)")
    p.add_argument("--check-thresholds", default=None,
                   help="path to a thresholds JSON; exit non-zero if a floor is breached")
    return p.parse_args()


def main() -> int:
    args = _parse_args()

    # Isolated, throwaway Chroma store so every run ingests fresh (no dedup
    # short-circuit) and the user's real index is untouched. Must be set before
    # importing ingest/retriever, which read CHROMA_PERSIST_DIR at import.
    os.environ["CHROMA_PERSIST_DIR"] = tempfile.mkdtemp(prefix="atb_eval_")

    # Put backend/ on the path; drop the script dir (holds a `datasets/` folder
    # that would shadow HuggingFace `datasets`).
    sys.path[:] = [pp for pp in sys.path if Path(pp).resolve() != HERE]
    if str(BACKEND) not in sys.path:
        sys.path.insert(0, str(BACKEND))

    from app.settings import Settings
    from ingestion.service import IngestionServiceV2
    from professor import ProfessorService
    from retriever import Retriever
    from tests.eval import eval_metrics

    book_path = Path(os.getenv("EVAL_BOOK", str(DEFAULT_BOOK)))
    questions_path = Path(os.getenv("EVAL_QUESTIONS", str(DEFAULT_QUESTIONS)))
    if not book_path.exists():
        print(f"[eval] book not found: {book_path}")
        print("[eval] see datasets/sample_book/README.md to add a book.")
        return 1

    settings = Settings(
        chunking_strategy=args.chunking,
        target_tokens=args.target_tokens,
        overlap_tokens=args.overlap,
        min_tokens=args.min_tokens,
    )
    questions = load_questions(questions_path)
    print(f"[eval] ingesting {book_path.name} (chunking={args.chunking} "
          f"target={args.target_tokens} overlap={args.overlap} min={args.min_tokens}) ...")
    ingestion = IngestionServiceV2(settings=settings)
    meta = ingestion.ingest(str(book_path), original_name=book_path.name)
    book_id = meta["book_id"]
    parser = meta.get("parser", "legacy")
    chunk_count = meta.get("chunk_count", 0)
    strategy = meta.get("chunking_strategy", args.chunking)

    retriever = Retriever()
    professor = ProfessorService()
    avg_chunk_tokens = _avg_chunk_tokens(retriever, meta.get("collection", ""))
    print(f"[eval] parser={parser} strategy={strategy} chunks={chunk_count} "
          f"avg_chunk_tokens={avg_chunk_tokens}")

    per_question: list[dict[str, Any]] = []
    latencies: list[float] = []
    for q in questions:
        category = q.get("category", "factual")
        t0 = time.perf_counter()
        chunks = retriever.query(book_id=book_id, query=q["question"], k=TOP_K)
        texts = [c["text"] for c in chunks]

        # out-of-scope questions have no gold chunk (refusal target, Phase 5) —
        # excluded from retrieval + faithfulness metrics here.
        recall: float | None
        faithfulness: dict[str, Any] | None
        answer_text = "[out_of_scope skipped]"
        if category == "out_of_scope":
            recall = None
            faithfulness = None
        elif args.no_llm:
            # Retrieval-only: score Recall@5 but never call the LLM.
            recall = eval_metrics.recall_at_k_multi(texts, q.get("gold_evidence", []))
            faithfulness = None
            answer_text = "[no-llm]"
        else:
            recall = eval_metrics.recall_at_k_multi(texts, q.get("gold_evidence", []))
            try:
                answer_text, _citations, _hist = professor.answer(
                    book_summary=meta["book_summary"], chunks=chunks,
                    question=q["question"], history=[],
                )
            except Exception as exc:  # keep the harness running on API hiccups
                answer_text = f"[error: {exc}]"
            faithfulness = (
                None if answer_text.startswith("[")
                else eval_metrics.faithfulness_proxy(answer_text, texts)
            )
        latencies.append((time.perf_counter() - t0) * 1000.0)

        per_question.append({
            "id": q["id"], "question": q["question"], "category": category,
            "gold_evidence": q.get("gold_evidence", []), "recall_at_5": recall,
            "retrieved_chunk_ids": [c.get("id") for c in chunks],
            "answer": answer_text, "faithfulness": faithfulness,
        })

    agg = eval_metrics.aggregate(per_question)
    latency_ms = round(sum(latencies) / len(latencies), 1) if latencies else 0.0
    stamp = datetime.now().strftime("%Y%m%dT%H%M%S")
    row = {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "git_sha": _git_sha(),
        "dataset_version": dataset_version(questions_path),
        "chunking_strategy": strategy,
        "target_tokens": args.target_tokens,
        "overlap": args.overlap,
        "min_tokens": args.min_tokens,
        "avg_chunks_per_doc": chunk_count,
        "avg_chunk_tokens": avg_chunk_tokens,
        "recall_at_5": agg["recall_at_5"],
        "faithfulness_proxy": agg["faithfulness_proxy"],
        "latency_ms": latency_ms,
    }

    _write_json(stamp, book_path.name, parser, agg, row, per_question)
    _append_sweep_csv(args.sweep_csv, stamp, row)

    print("=" * 60)
    for key in CSV_FIELDS:
        print(f"  {key:<20}: {row[key]}")
    print("=" * 60)

    if args.check_thresholds:
        failures = check_thresholds(agg, load_thresholds(args.check_thresholds))
        if failures:
            print("gate: FAIL")
            for f in failures:
                print(f"  - {f}")
            return 1
        print("gate: PASS")
    return 0


def _avg_chunk_tokens(retriever: Any, collection_name: str) -> float:
    if not collection_name:
        return 0.0
    try:
        coll = retriever.client.get_collection(collection_name)
        metas = coll.get(include=["metadatas"]).get("metadatas") or []
        counts = [int(m.get("token_count", 0)) for m in metas]
        return round(sum(counts) / len(counts), 1) if counts else 0.0
    except Exception:
        return 0.0


def _write_json(
    stamp: str, book: str, parser: str, agg: dict[str, Any],
    row: dict[str, Any], per_question: list[dict[str, Any]],
) -> None:
    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    result = {
        "book": book, "parser": parser,
        "embedding_model": os.getenv("EMBEDDING_MODEL", "all-MiniLM-L6-v2"),
        "top_k": TOP_K, "config": row, "metrics": agg,
        "per_question": per_question,
    }
    (RUNS_DIR / f"{stamp}.json").write_text(
        json.dumps(result, indent=2), encoding="utf-8"
    )


def _append_sweep_csv(sweep_csv: str | None, stamp: str, row: dict[str, Any]) -> None:
    SWEEPS_DIR.mkdir(parents=True, exist_ok=True)
    path = Path(sweep_csv) if sweep_csv else SWEEPS_DIR / f"{stamp}.csv"
    write_header = not path.exists()
    with path.open("a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDS)
        if write_header:
            writer.writeheader()
        writer.writerow(row)


if __name__ == "__main__":
    raise SystemExit(main())

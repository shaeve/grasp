# Sample eval book — The Veltrine Mariner's Handbook

`the_veltrine_handbook.docx` is a **fully fictional** guild manual written for
this repo. Its facts are invented, so a model can only answer the eval
questions by **retrieving from the text** — it cannot fall back on world
knowledge. This makes Recall and faithfulness meaningful. The file is original
work committed under the repo's license (~38 KB, well under 1 MB).

It is a `.docx` on purpose: both the legacy `python-docx` parser and Docling
ingest DOCX with heading structure, so the same book scores the legacy pipeline
and the Phase 1 Docling pipeline fairly.

## Files

- `the_veltrine_handbook.docx` — the book (committed).
- `build_book.py` — regenerates the docx: `python build_book.py`.
- `questions.jsonl` — 15 labelled Q/A. Each line:
  - `question` — the user question.
  - `answer` — a short reference answer (human-readable).
  - `evidence` — a phrase that appears **verbatim** in the book; a retrieved
    chunk counts as relevant for Recall@5 if it contains this phrase.

## Metrics (computed by `../../run.py`)

- **Recall@5** — fraction of questions where at least one of the top-5
  retrieved chunks contains the gold `evidence` phrase. Chunker-agnostic.
- **Faithfulness proxy** — fraction of answers with **no** unsupported
  ("non-quoted") claim, where a sentence is unsupported if fewer than 60% of
  its content words appear in the retrieved chunks.

## Using a different / harder book

Point the harness at any PDF/DOCX/TXT and your own questions:

```bash
EVAL_BOOK=/path/to/book.pdf EVAL_QUESTIONS=/path/to/questions.jsonl \
  uv run python tests/eval/run.py
```

Each question needs `question` + `evidence` (a verbatim phrase from the book).

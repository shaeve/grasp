# Experiments

Reproducible notebooks that back every Decision Ledger row in `ARCHITECTURE.md`.
Each notebook imports the **same** shared helpers, runs against the **same**
frozen dataset, and appends one row per config to its experiment's
`results.csv`. The goal is that "better" is always a number, never an opinion.

## Notebooks

| Notebook | Tests | Imports from | Metrics | Decision Ledger row |
|---|---|---|---|---|
| `embedding/compare_minilm_vs_bge.ipynb` | MiniLM vs BGE-large-en-v1.5 | `backend.embedding.registry`, `backend.retrieval`, `shared.*` | Recall@5, Recall@10, MRR, embed_latency_ms, chunks/sec, vector_dim | #3 |
| `retrieval/compare_hybrid_vs_vector.ipynb` | vector / bm25 / hybrid / hybrid+rerank | `backend.retrieval.*`, `shared.*` | Recall@5, Recall@10, MRR, Precision@5, latency p50/p95 | #4, #5 |
| `retrieval/compare_query_rewriting.ipynb` | hybrid (no rerank) ± query rewriting | `backend.retrieval.*`, `backend.retrieval.query_rewriter`, `shared.*` | MRR, Recall@1/@5, Precision@5, per-category Recall@5, latency p50/p95 | #6 |
| `retrieval/compare_hyde.ipynb` | baseline / +rewrite / +HyDE / +both | `backend.retrieval.*`, `backend.retrieval.hyde`, `shared.*` | MRR, Recall@1/@5, Precision@5, per-category Recall@5, latency p50/p95 | #7 |
| `topic_modeling/*` | (Phase 6) | — | — | #12 |

## Shared helpers (`shared/`)

- `dataset.py` — `load_dataset(expected_version=...)`, `dataset_version()`, `in_scope()`.
- `metrics.py` — `recall_at_k`, `precision_at_k`, `mrr`, `hit_at_k`, `percentile` (content-based relevance via gold evidence phrases).
- `run_logger.py` — `log_run(experiment, config, metrics, notes, results_csv)` stamps timestamp, git_sha, `dataset_version` (read from the live `VERSION` file, never a literal) and `config_json`.
- `plot.py` — `bar_chart`, `line_chart`.

## How to add a new experiment

1. Copy `_template.ipynb` into the right subfolder (`embedding/`, `retrieval/`, `topic_modeling/`).
2. `from shared import dataset, metrics, run_logger, plot` and load the frozen set with `dataset.load_dataset(expected_version="v2")`.
3. Run each config, collecting a `metrics` dict (Recall@K, MRR, latency percentiles, …).
4. Call `run_logger.log_run(experiment, config, metrics, notes, results_csv=".../results.csv")` once per config, and plot with `plot.bar_chart`.
5. Write the verdict against the Decision Ledger acceptance criterion in the final cell **and** update the row in `ARCHITECTURE.md` with the actual numbers.

## Frozen evaluation set

All experiments run against **dataset `v2`** — `backend/tests/eval/datasets/sample_book/questions.jsonl` (30 Q/A: 8 factual · 8 paraphrased · 6 multi-hop · 4 distractor · 4 out-of-scope). Notebooks assert the version at load time; bump the `VERSION` file and this callout together when the set changes, and never silently re-score old results against a new set.

## Per-experiment CSV schema

Every `results.csv` starts with `timestamp, git_sha, dataset_version, experiment`, then experiment-specific columns, and ends with `config_json, notes`. Rows are appended by `run_logger.log_run`; the committed header defines the columns.

The flattened config columns (`strategy`, `rerank`, `model`, …) are the readable schema and stay per-experiment. `config_json` is the lossless copy of the same `config` dict, so a row is still fully interpretable when a later experiment introduces a knob the committed header has no column for.

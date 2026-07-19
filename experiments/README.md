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
- `metrics.py` — `recall_at_k`, `precision_at_k`, `mrr`, `hit_at_k`, `percentile` (content-based relevance via gold evidence phrases), plus the per-category helpers below.
- `run_logger.py` — `log_run(...)` (stamps timestamp, git_sha, `dataset_version` read from the live `VERSION` file, and `config_json`) and `require_env(*keys)`.
- `plot.py` — `bar_chart`, `line_chart`.

### `require_env(*keys)` — fail fast on a missing environment

Call it at the **top** of every notebook whose configs reach an LLM:

```python
run_logger.require_env('GROQ_API_KEY')
```

It loads `backend/.env` by absolute path (never the caller's cwd) and raises
`RuntimeError` naming every unset key. An empty string counts as missing. Skip
it and a missing key degrades the transform to a silent passthrough, producing a
zero delta that is indistinguishable from a real measurement — see Lesson (a).

### Config sanity warning

`log_run` emits a `ConfigSanityWarning` when a run logs an **all-defaults**
config (every boolean toggle `False`) while *not* being named as a control
(`baseline` / `default` / `control` in the experiment name or notes). It is a
warning, never an exception. Configs with no boolean knobs are exempt.

### Metric variance warning

Declare the metrics your verdict rests on:

```python
run_logger.log_run(..., primary_metrics=['mrr', 'recall_at_1'])
```

Once ≥ 2 rows exist for the same experiment and dataset version, `log_run`
computes the max pairwise spread per declared metric and emits a
`MetricVarianceWarning` for any that moved **< 0.5pp** — the signature of a
saturated metric that cannot support a verdict. Only rate-valued (0..1) columns
are judged, so latency columns are never flagged. See Lesson (b).

### Per-category breakdowns

```python
results = [{**q, 'ranked_texts': [h['text'] for h in svc.query(book_id, q['question'], k=5)]}
           for q in scope]
metrics.per_category_recall(results, 5)   # {'factual': 1.0, 'paraphrased': 1.0, ...}
metrics.per_category_mrr(results)         # rank-based; still moves when Recall@k has not
```

Spreading the dataset row (`{**q, ...}`) carries `category` and `gold_evidence`
along for free. Records with empty `gold_evidence` (out-of-scope questions) are
dropped rather than scored a vacuous 1.0. Do not hand-roll this — see Lesson (c).

## How to add a new experiment

1. Copy `_template.ipynb` into the right subfolder (`embedding/`, `retrieval/`, `topic_modeling/`).
2. `from shared import dataset, metrics, run_logger, plot`, then **call `run_logger.require_env(...)` for every key your configs need** before anything else, and load the frozen set with `dataset.load_dataset(expected_version="v2")`.
3. Run each config, building one `{**q, "ranked_texts": [...]}` record per question. Aggregate with `shared.metrics` — including `per_category_recall` / `per_category_mrr` — rather than writing your own breakdown loop.
4. Call `run_logger.log_run(experiment, config, metrics, notes, results_csv=".../results.csv", primary_metrics=[...])` once per config, and plot with `plot.bar_chart`. **Read the warnings it prints** — a `ConfigSanityWarning` or `MetricVarianceWarning` means the row you just wrote may not mean what you think.
5. Prefer rank-sensitive primaries (MRR, Recall@1) and added latency over set-based ones (Recall@k, Precision@k) on this dataset; the latter are saturated.
6. Write the verdict against the Decision Ledger acceptance criterion in the final cell **and** update the row in `ARCHITECTURE.md` with the actual numbers.

## Lessons from Phase 3

Three things Phase 3 learned the expensive way. Each now has a guard in the
framework, so the next experiment cannot repeat them silently.

**(a) The dotenv bug — a silent passthrough looks exactly like a null result.**
The first run of the query-rewriting experiment (Decision Ledger #6) reported a
clean zero delta and zero added latency. Both were artifacts: `load_dotenv()`
resolves relative to the caller's cwd, the notebook ran from
`experiments/retrieval/`, no `.env` was found, `GROQ_API_KEY` stayed empty, and
the rewriter fell back to returning the query unchanged — no LLM call, no error,
no warning. The numbers were internally consistent and completely meaningless.
*Guard:* `require_env(*keys)` at the top of every notebook, plus
`query_rewriter.py` / `hyde.py` now loading `backend/.env` by absolute path.
*Tell:* an LLM-backed config whose added latency is ~0ms did not call an LLM.

**(b) The ceiling problem — an acceptance criterion that cannot fire.**
The test book chunks to 7 chunks; at k=5 every config returns nearly the same
*set*. Recall@5, per-category Recall@5 and Precision@5 are therefore pinned by
construction, and Decision Ledger rows #4–#7 each shipped with a "≥ 5pp
Recall@5" leg that was unsatisfiable before a single query ran. Only the
rank-sensitive metrics moved at all (MRR +0.32pp to +4.49pp; HyDE moved Recall@1
+3.85pp). *Guard:* declare `primary_metrics` and `log_run` warns when one shows
< 0.5pp spread across configs. *Rule of thumb:* on this dataset, choose MRR,
Recall@1 and added latency as primaries; treat set-based metrics as sanity
checks, not verdict inputs. The real fix — a second, larger book — is deferred
in `FUTURE_WORK.md`.

**(c) Ad-hoc category logic — the same metric written three times.**
`compare_hybrid_vs_vector`, `compare_query_rewriting` and `compare_hyde` each
hand-rolled an identical `by_cat` accumulation loop, while per-category Recall@5
was load-bearing for three Decision Ledger verdicts. They happened to agree;
nothing enforced it. *Guard:* `metrics.per_category_recall` /
`metrics.per_category_mrr` are now the single definition, unit-tested, and they
handle the out-of-scope records that a naive loop scores as a vacuous 1.0.

## Frozen evaluation set

All experiments run against **dataset `v2`** — `backend/tests/eval/datasets/sample_book/questions.jsonl` (30 Q/A: 8 factual · 8 paraphrased · 6 multi-hop · 4 distractor · 4 out-of-scope). Notebooks assert the version at load time; bump the `VERSION` file and this callout together when the set changes, and never silently re-score old results against a new set.

## Per-experiment CSV schema

Every `results.csv` starts with `timestamp, git_sha, dataset_version, experiment`, then experiment-specific columns, and ends with `config_json, notes`. Rows are appended by `run_logger.log_run`; the committed header defines the columns.

The flattened config columns (`strategy`, `rerank`, `model`, …) are the readable schema and stay per-experiment. `config_json` is the lossless copy of the same `config` dict, so a row is still fully interpretable when a later experiment introduces a knob the committed header has no column for.

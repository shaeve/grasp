# Eval CI Gating — Design (feature #6)

## Intent and why

grasp already has a golden RAG eval harness (`backend/tests/eval/`): a fictional
book, 30 labelled questions, and `run.py` (via `make eval`) that reports
Recall@5, a faithfulness proxy, latency, and chunk stats. Nothing enforces it:
`run.py` always exits 0, and there is no CI, so a change that quietly degrades
retrieval quality can land unnoticed. This feature completes the production-RAG
story (the portfolio "Project 1" benchmark the user is building toward) by
adding a pass/fail quality gate and wiring it into GitHub Actions on every push
and pull request.

## Goals

- `run.py` can **fail** a run: compare metrics against configured floors and
  exit non-zero when breached, with a clear message.
- A **retrieval-only mode** (`--no-llm`) so the hard gate is deterministic and
  needs no API key (Recall@5 uses only local MiniLM embeddings).
- A versioned **thresholds file** in the repo holding the quality floors.
- A **GitHub Actions** workflow: a required job that runs the unit suite plus
  the deterministic eval gate, and a separate optional job that runs the full
  faithfulness eval only when a `GROQ_API_KEY` secret is present (reporting, not
  blocking).

## Non-goals

- Changing the eval dataset or the metric definitions (they already exist and
  are fine).
- Hard-gating faithfulness (it needs a billable, occasionally flaky LLM call, so
  it reports but never blocks the required check).
- Gating on latency (CI runner speed varies, so a latency floor would be noisy);
  latency stays a reported metric.
- Auto-tuning retrieval, or any change to ingestion/retrieval behavior.

## Approaches considered

1. **Deterministic hard gate + optional LLM job (chosen).** The required check
   gates on Recall@5 only, which is deterministic and free; faithfulness runs in
   a second job that is skipped cleanly when no secret is set. Best balance of
   reliable blocking and full reporting.
2. **Deterministic only.** Simpler, but never exercises the answer/faithfulness
   path in CI even on the owner's own pushes.
3. **Full gate with LLM.** Blocks on faithfulness too, but makes the required
   check billable and flaky and unusable on forks. Rejected.

## Design

### 1. Gating logic in `run.py` (pure, unit-tested helpers)

- `--no-llm` flag: when set, skip every `professor.answer` call; compute
  Recall@5 + latency + chunk stats only; faithfulness is `None`/skipped. (The
  out-of-scope path already skips the LLM; this generalizes it to all
  questions.)
- `--check-thresholds PATH` flag: after the run, load the thresholds file and
  compare. On any breach, print each failure and return exit code 1; otherwise
  print "gate: PASS" and return 0.
- Two new pure helpers (so tests avoid heavy ingestion, matching the existing
  `test_eval_run.py` pattern):
  - `load_thresholds(path) -> dict`
  - `check_thresholds(agg, thresholds) -> list[str]` — returns a list of
    human-readable failure strings (empty = pass). Only keys present in the
    thresholds file are enforced; a `None` metric (e.g. faithfulness in
    `--no-llm` mode) is never counted as a failure.

### 2. `backend/tests/eval/thresholds.json`

```json
{ "min_recall_at_5": <floor> }
```

The floor is set from a baseline `--no-llm` run captured during the build,
rounded down to a safe margin below the observed value (so normal variation does
not flake the gate, but a real regression trips it). `faithfulness` is omitted
from the hard gate (optional job reports it).

### 3. `.github/workflows/ci.yml`

- **Job `tests-and-eval` (required):** Ubuntu, Python 3.11, install `uv`, cache
  the uv environment and the HuggingFace model dir, `uv sync`, then run the unit
  suite (`pytest backend/tests/unit`) and the deterministic gate
  (`python backend/tests/eval/run.py --no-llm --check-thresholds backend/tests/eval/thresholds.json`).
  Fails the build if either fails.
- **Job `faithfulness` (optional, non-blocking):** runs the full eval with the
  LLM; its first step checks whether `GROQ_API_KEY` is set and exits early
  (success) if not, so forks and secret-less runs pass trivially. Branch
  protection, if enabled, requires only `tests-and-eval`.

### 4. Known tradeoff

The eval install is heavy (sentence-transformers + torch + docling), so CI runs
take a few minutes even with caching. Acceptable for a per-push quality gate; if
it becomes a problem later, a lighter legacy-docx parse path for the eval book
is the fallback (out of scope here).

## What the builder decides

- Exact floor value in `thresholds.json` (from the baseline run).
- CI cache keys and the precise `uv`/action versions.
- The exact shape of the optional job's "secret present?" guard.

# Eval CI Gating Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make the existing golden RAG eval enforceable: a deterministic pass/fail gate in `run.py` plus a GitHub Actions workflow that blocks regressions on every push/PR.

**Architecture:** Add CLI flags and pure gating helpers to `backend/tests/eval/run.py`, a versioned `thresholds.json`, and `.github/workflows/ci.yml` (required deterministic job + optional faithfulness job). No change to the dataset, metrics, ingestion, or retrieval.

**Tech Stack:** Python 3.11, pytest, GitHub Actions, uv.

**Spec:** docs/superpowers/specs/2026-12-27-eval-ci-gating-design.md

## Global Constraints

- No change to `eval_metrics.py`, the dataset, ingestion, or retrieval behavior.
- Gate on Recall@5 only; never hard-gate faithfulness; never gate latency.
- The deterministic gate must run with no API key.
- Commit messages end with the `Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>` line.

## Review Focus

1. **`--no-llm` skips every LLM call**, not just out-of-scope ones: `professor.answer` is never invoked, faithfulness is `None`. (Task 1.)
2. **`check_thresholds` enforces only keys present in the file** and treats a `None` metric as not-a-failure, so `--no-llm` (faithfulness None) never trips the gate. (Task 1.)
3. **Exit code is 1 on breach, 0 on pass**, and the breach message names the metric, floor, and actual value. (Task 1.)
4. **Optional CI job is a no-op success when `GROQ_API_KEY` is absent** (forks / secret-less), so it never blocks. (Task 3.)
5. **Required CI job needs no secret** and runs the unit suite + deterministic gate. (Task 3.)

---

### Task 1: Gating logic + flags in run.py

**Files:**
- Modify: `backend/tests/eval/run.py`
- Test: `backend/tests/unit/test_eval_run.py`

**Interfaces:**
- Consumes: `eval_metrics.aggregate(...)` output dict (keys `recall_at_5`, `faithfulness_proxy`, ...).
- Produces:
  - `load_thresholds(path: str | Path) -> dict`
  - `check_thresholds(agg: dict, thresholds: dict) -> list[str]` (empty = pass; each string names metric, floor, actual)
  - `_parse_args()` gains `--no-llm` (bool) and `--check-thresholds` (path or None)
  - `main()` honors both: `--no-llm` skips `professor.answer` for all questions; `--check-thresholds` makes `main()` return 1 on any failure string, else 0.

- [ ] **Step 1: Write failing tests** in `test_eval_run.py`:
  - `test_parse_args_gate_flags`: argv `["run.py","--no-llm","--check-thresholds","t.json"]` → `args.no_llm is True`, `args.check_thresholds == "t.json"`; and defaults give `no_llm False`, `check_thresholds None`.
  - `test_load_thresholds` (tmp file `{"min_recall_at_5":0.8}`) → dict equal.
  - `test_check_thresholds_pass`: `agg={"recall_at_5":0.9}`, thr `{"min_recall_at_5":0.8}` → `[]`.
  - `test_check_thresholds_fail_names_metric`: `agg={"recall_at_5":0.5}`, thr `{"min_recall_at_5":0.8}` → one string containing `"recall_at_5"`, `"0.8"`, `"0.5"`.
  - `test_check_thresholds_ignores_absent_and_none`: thr `{"min_recall_at_5":0.8,"min_faithfulness_proxy":0.9}`, `agg={"recall_at_5":0.95,"faithfulness_proxy":None}` → `[]` (None never fails; recall passes).

- [ ] **Step 2: Run tests, verify they fail** — Run: `cd backend && python -m pytest tests/unit/test_eval_run.py -q`. Expected: FAIL (new names/attrs missing).

- [ ] **Step 3: Implement** in `run.py`:
  - Add `--no-llm` (`action="store_true"`) and `--check-thresholds` (`default=None`) to `_parse_args`.
  - `load_thresholds(path)`: read + `json.loads`.
  - `check_thresholds(agg, thresholds)`: for each `min_<metric>` key, let `actual = agg.get(<metric>)`; skip if `actual is None`; if `actual < floor`, append `f"{<metric>}: {actual} < floor {floor}"`. Return the list.
  - In `main()`: when `args.no_llm`, take the LLM-skip branch for all questions (recall still computed, `faithfulness=None`, `answer_text="[no-llm]"`). After `agg`, if `args.check_thresholds`: compute failures, print each (or "gate: PASS"), and `return 1 if failures else 0` (keep the existing JSON/CSV writes before returning).

- [ ] **Step 4: Run tests, verify pass** — Run: `cd backend && python -m pytest tests/unit/test_eval_run.py -q`. Expected: PASS.

- [ ] **Step 5: Commit** — `git add backend/tests/eval/run.py backend/tests/unit/test_eval_run.py && git commit`.

### Task 2: Baseline thresholds.json

**Files:**
- Create: `backend/tests/eval/thresholds.json`

**Interfaces:**
- Consumes: Task 1's `--no-llm --check-thresholds`.

- [ ] **Step 1: Capture a baseline** — Run: `cd backend && python tests/eval/run.py --no-llm` and read the printed `recall_at_5`.

- [ ] **Step 2: Write `thresholds.json`** `{ "min_recall_at_5": <floor> }` where floor = baseline rounded down to a safe margin (e.g. floor the baseline to one decimal, then subtract 0.0–0.1 so normal variation passes but a real drop fails). Record the baseline and chosen floor in the ledger.

- [ ] **Step 3: Verify the gate PASSES at the floor** — Run: `cd backend && python tests/eval/run.py --no-llm --check-thresholds tests/eval/thresholds.json; echo EXIT=$?`. Expected: prints `gate: PASS`, `EXIT=0`.

- [ ] **Step 4: Verify the gate FAILS below the floor** — temporarily run with an impossible floor to confirm non-zero exit: `python -c "import json;json.dump({'min_recall_at_5':1.01},open('/tmp/hi.json','w'))"` then `python tests/eval/run.py --no-llm --check-thresholds /tmp/hi.json; echo EXIT=$?`. Expected: `EXIT=1`. (Do not commit the temp file.)

- [ ] **Step 5: Commit** — `git add backend/tests/eval/thresholds.json && git commit`.

### Task 3: GitHub Actions workflow

**Files:**
- Create: `.github/workflows/ci.yml`

- [ ] **Step 1: Write `ci.yml`** with `on: [push, pull_request]` and two jobs:
  - `tests-and-eval` (required): ubuntu-latest; checkout; install uv (`astral-sh/setup-uv`); setup Python 3.11; cache uv + the HF model dir (`~/.cache/huggingface`); `uv sync`; run `cd backend && uv run python -m pytest tests/unit -q`; then `cd backend && uv run python tests/eval/run.py --no-llm --check-thresholds tests/eval/thresholds.json`.
  - `faithfulness` (optional, non-blocking): ubuntu-latest; same setup; a first step that sets an output `have_key` from whether `secrets.GROQ_API_KEY` is non-empty; subsequent eval step guarded `if: steps.<id>.outputs.have_key == 'true'`, running the full eval with `env: GROQ_API_KEY: ${{ secrets.GROQ_API_KEY }}`. When the key is absent the job completes green with the eval step skipped.

- [ ] **Step 2: Validate YAML** — Run: `python -c "import yaml,sys; yaml.safe_load(open('.github/workflows/ci.yml')); print('yaml ok')"`. Expected: `yaml ok`. (If pyyaml is unavailable, read the file and verify structure by eye.)

- [ ] **Step 3: Commit** — `git add .github/workflows/ci.yml && git commit`.

## Final verification

- [ ] Run the full backend unit suite: `cd backend && python -m pytest tests/unit -q`. Expected: all pass.
- [ ] Confirm the deterministic gate passes end-to-end: `cd backend && python tests/eval/run.py --no-llm --check-thresholds tests/eval/thresholds.json; echo EXIT=$?` → `EXIT=0`.

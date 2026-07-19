"""One logging entry point every experiment notebook reuses.

`log_run` appends a single row to a per-experiment `results.csv`, always
stamping timestamp, git_sha and dataset_version so runs are comparable and
reproducible. Rows align to the CSV's existing header (extra keys ignored,
missing keys blank), so the committed header-only scaffolds define the schema.

The flattened config columns (`strategy`, `rerank`, `model`, …) stay the
human-readable schema; `config_json` carries the same config losslessly so a
row remains interpretable even when a later experiment adds a knob the
committed header never had a column for.
"""

from __future__ import annotations

import csv
import json
import os
import subprocess
import warnings
from datetime import datetime
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from shared import dataset

# repo_root/backend/.env — resolved from this file, never from the caller's cwd.
_BACKEND_ENV = Path(__file__).resolve().parents[2] / "backend" / ".env"

# Words in the experiment name / notes that mark a run as a deliberate control.
_BASELINE_MARKERS = ("baseline", "default", "control")

# A primary metric that moves less than this across every config is not
# measuring anything on this dataset.
_VARIANCE_THRESHOLD_PP = 0.5


class ConfigSanityWarning(UserWarning):
    """A logged run looks like its config never reached the code path."""


class MetricVarianceWarning(UserWarning):
    """A declared primary metric is saturated — it cannot separate the configs."""


def require_env(*keys: str) -> None:
    """Fail fast if any of `keys` is unset — call this at the top of a notebook.

    Loads `backend/.env` by absolute path first. A bare `load_dotenv()` resolves
    from the caller's cwd, so a notebook run from `experiments/retrieval/` finds
    no `.env`, leaves `GROQ_API_KEY` empty, and every LLM-backed transform
    degrades to a silent passthrough — which is exactly how the first run of
    Phase 3 Commit 8 produced a bogus zero delta with no error.
    """
    if _BACKEND_ENV.exists():
        load_dotenv(_BACKEND_ENV)
    missing = [k for k in keys if not os.getenv(k)]
    if missing:
        raise RuntimeError(
            f"missing required env var(s): {', '.join(missing)}. "
            f"Checked {_BACKEND_ENV}. Experiments that need an LLM silently fall "
            "back to passthrough without these, producing a zero delta that looks "
            "like a real measurement — set them before running."
        )


def _warn_if_config_looks_unapplied(
    experiment: str, config: dict[str, Any], notes: str
) -> None:
    """Warn when a non-baseline run logs an all-defaults (nothing enabled) config."""
    toggles = [v for v in config.values() if isinstance(v, bool)]
    if not toggles or any(toggles):
        return
    label = f"{experiment} {notes}".lower()
    if any(marker in label for marker in _BASELINE_MARKERS):
        return
    warnings.warn(
        f"run '{notes or experiment}' logged an all-defaults config "
        f"({json.dumps(config, sort_keys=True, default=str)}) but is not named as a "
        "baseline — the config likely was not applied to the code path. Verify the "
        "knob reaches the retriever before trusting this row.",
        ConfigSanityWarning,
        stacklevel=3,
    )


def _warn_on_saturated_metrics(
    path: Path, experiment: str, dataset_version: str, primary_metrics: list[str]
) -> None:
    """Warn when a declared primary metric barely moves across the logged configs.

    Compares every row already in this CSV for the same experiment and dataset
    version, so the check strengthens as configs accumulate. Only rate-valued
    columns (0..1) are judged — "pp" is meaningless for a latency in ms.
    """
    with path.open(encoding="utf-8", newline="") as f:
        rows = [
            r for r in csv.DictReader(f)
            if r.get("experiment") == experiment
            and r.get("dataset_version") == dataset_version
        ]
    if len(rows) < 2:
        return

    for metric in primary_metrics:
        values: list[float] = []
        for r in rows:
            try:
                values.append(float(r[metric]))
            except (KeyError, TypeError, ValueError):
                continue
        if len(values) < 2 or not all(0.0 <= v <= 1.0 for v in values):
            continue
        spread_pp = (max(values) - min(values)) * 100.0
        if spread_pp < _VARIANCE_THRESHOLD_PP:
            warnings.warn(
                f"metric '{metric}' shows {spread_pp:.2f}pp variance across "
                f"{len(values)} configs (< {_VARIANCE_THRESHOLD_PP}pp) — likely "
                "dataset saturation rather than a genuine tie. Consider MRR / "
                "Recall@1 / added_latency as primary.",
                MetricVarianceWarning,
                stacklevel=3,
            )


def git_sha() -> str:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            capture_output=True, text=True, check=True,
        )
        return out.stdout.strip() or "unknown"
    except Exception:
        return "unknown"


def log_run(
    experiment: str,
    config: dict[str, Any],
    metrics: dict[str, Any],
    notes: str,
    results_csv: str | Path,
    dataset_version: str | None = None,
    primary_metrics: list[str] | None = None,
) -> dict[str, Any]:
    """Append one row to `results_csv` and return the row that was written.

    `dataset_version` defaults to the live VERSION file rather than a literal,
    so bumping the frozen set can never leave rows stamped with a stale version.

    Declare `primary_metrics` to have the logger tell you when the metric your
    verdict rests on has stopped discriminating between configs.
    """
    _warn_if_config_looks_unapplied(experiment, config, notes)
    version = dataset_version or dataset.dataset_version()
    row: dict[str, Any] = {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "git_sha": git_sha(),
        "dataset_version": version,
        "experiment": experiment,
        **config,
        **metrics,
        "config_json": json.dumps(config, sort_keys=True, default=str),
        "notes": notes,
    }
    path = Path(results_csv)
    path.parent.mkdir(parents=True, exist_ok=True)

    header: list[str] | None = None
    if path.exists() and path.stat().st_size > 0:
        with path.open(encoding="utf-8", newline="") as f:
            header = next(csv.reader(f), None)
    fieldnames = header or list(row.keys())

    write_header = header is None
    with path.open("a", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        if write_header:
            writer.writeheader()
        writer.writerow({k: row.get(k, "") for k in fieldnames})

    if primary_metrics:
        _warn_on_saturated_metrics(path, experiment, version, primary_metrics)
    return row

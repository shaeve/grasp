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
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Any

from shared import dataset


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
) -> dict[str, Any]:
    """Append one row to `results_csv` and return the row that was written.

    `dataset_version` defaults to the live VERSION file rather than a literal,
    so bumping the frozen set can never leave rows stamped with a stale version.
    """
    row: dict[str, Any] = {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "git_sha": git_sha(),
        "dataset_version": dataset_version or dataset.dataset_version(),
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
    return row

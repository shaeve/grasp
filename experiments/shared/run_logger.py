"""One logging entry point every experiment notebook reuses.

`log_run` appends a single row to a per-experiment `results.csv`, always
stamping timestamp, git_sha and dataset_version so runs are comparable and
reproducible. Rows align to the CSV's existing header (extra keys ignored,
missing keys blank), so the committed header-only scaffolds define the schema.
"""

from __future__ import annotations

import csv
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Any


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
    dataset_version: str = "v2",
) -> dict[str, Any]:
    """Append one row to `results_csv` and return the row that was written."""
    row: dict[str, Any] = {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "git_sha": git_sha(),
        "dataset_version": dataset_version,
        "experiment": experiment,
        **config,
        **metrics,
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

"""Load the frozen evaluation dataset for experiment notebooks."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

# repo_root/backend/tests/eval/datasets/sample_book
_DATA = (
    Path(__file__).resolve().parents[2]
    / "backend" / "tests" / "eval" / "datasets" / "sample_book"
)


def dataset_version(data_dir: Path | None = None) -> str:
    d = data_dir or _DATA
    vfile = d / "VERSION"
    return vfile.read_text(encoding="utf-8").strip() if vfile.exists() else "v1"


def load_dataset(
    data_dir: Path | None = None, expected_version: str | None = None
) -> list[dict[str, Any]]:
    """Load questions.jsonl. If `expected_version` is given, assert it matches."""
    d = data_dir or _DATA
    version = dataset_version(d)
    if expected_version is not None and version != expected_version:
        raise AssertionError(
            f"dataset version mismatch: found {version}, expected {expected_version}"
        )
    lines = (d / "questions.jsonl").read_text(encoding="utf-8").splitlines()
    return [json.loads(ln) for ln in lines if ln.strip()]


def in_scope(questions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Questions with a gold chunk (excludes out-of-scope / refusal targets)."""
    return [q for q in questions if q.get("category") != "out_of_scope"]

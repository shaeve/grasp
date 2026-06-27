# Changelog
All notable changes to AskTheBook. Newest first.
Format: Keep a Changelog 1.1.0 · Semantic-ish versioning per phase.

## [Unreleased] — Phase 1

### Commit 1: pyproject.toml + Makefile + uv lockfile
- **What:** Replace flat `requirements.txt` with `pyproject.toml` (default/dev/eval groups) managed by `uv`; add a `Makefile` (install/run/test/eval) and `uv.lock`.
- **Why:** ARCHITECTURE.md §3 item — flat requirements give an unstable dep graph; Pre-Phase 0 needs a pinned, grouped dependency tree before anything else.
- **Files:** added `pyproject.toml`, `Makefile`, `uv.lock`, root `.gitignore`, `CHANGELOG.md`, and the `ARCHITECTURE.md` spec (now tracked); modified `requirements.txt` (now a pointer) and `README.md` (Setup section).
- **Migration notes:** install with `uv sync --all-groups` (or `make install`). `requires-python` is `>=3.11,<3.13`. Tooling config (ruff/mypy/pytest) now lives in `pyproject.toml`.
- **Eval delta:** n/a — harness not yet built.

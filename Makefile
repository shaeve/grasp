# AskTheBook — developer tasks. Requires `uv` (https://docs.astral.sh/uv/).
.PHONY: install run test eval lock lint

# Install all dependency groups (default + dev + eval) into a uv-managed venv.
install:
	uv sync --all-groups

# Refresh uv.lock without installing.
lock:
	uv lock

# Boot the FastAPI app (flat imports require cwd=backend).
run:
	cd backend && uv run python main.py

# Run the unit test suite.
test:
	uv run pytest

# Run the RAG evaluation harness (Recall@5 + faithfulness proxy).
eval:
	cd backend && uv run python tests/eval/run.py

# Lint + type-check new code.
lint:
	uv run ruff check backend experiments
	uv run mypy backend experiments/shared

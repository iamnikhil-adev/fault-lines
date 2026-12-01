# Entry points. Run inside WSL2 Ubuntu.
# The venv lives on the Linux filesystem: /mnt/c is too slow for torch.
export UV_PROJECT_ENVIRONMENT ?= $(HOME)/.venvs/faultlines
UV_RUN = uv run --locked

.PHONY: setup check lint types test

setup:
	uv sync --locked
	$(UV_RUN) pre-commit install

check: lint types test

lint:
	$(UV_RUN) ruff check .
	$(UV_RUN) ruff format --check .

types:
	$(UV_RUN) mypy

test:
	$(UV_RUN) pytest -q

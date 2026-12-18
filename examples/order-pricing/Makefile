.PHONY: install format lint typecheck test layers design check

install:      ## Install deps and git hooks
	uv sync
	uv run pre-commit install

format:       ## Auto-format and auto-fix
	uv run ruff format .
	uv run ruff check --fix .

lint:
	uv run ruff check .
	uv run ruff format --check .

typecheck:
	uv run mypy

test:
	uv run pytest

layers:       ## Enforce architecture boundaries
	uv run lint-imports

design:       ## SOLID / design-pattern checks on every class and function
	uv run python tools/design_check.py src

check: lint typecheck layers design test   ## Everything CI runs

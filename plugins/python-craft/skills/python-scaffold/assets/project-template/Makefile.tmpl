.PHONY: install format lint typecheck test layers design security audit check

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

security:     ## Security: ruff's bandit rules (S) run in lint; this adds framework/crypto checks
	uv run python tools/security_check.py src

audit:        ## Vulnerable or outdated dependencies (needs network)
	uv run pip-audit --skip-editable
	uv run python tools/dependency_check.py

check: lint typecheck layers design security test   ## Everything CI runs

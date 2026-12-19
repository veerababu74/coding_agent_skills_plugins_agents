.PHONY: install format lint typecheck test layers design security ai docs docs-outline docs-render audit check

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

ai:           ## LLM-code checks (timeouts, model ids, agent loops); no-op without LLM code
	uv run python tools/ai_check.py src

docs:         ## Module docs: a page per package, every public symbol, valid diagrams, not stale
	uv run python tools/module_docs.py check

docs-outline: ## Create missing doc pages and refresh their generated sections
	uv run python tools/module_docs.py outline

docs-render:  ## Render every Mermaid diagram with mermaid-cli to catch syntax errors (needs Node)
	mkdir -p .docs-render
	for page in docs/*.md docs/modules/*.md; do \
		npx -y @mermaid-js/mermaid-cli -q -i $$page -o .docs-render/$$(basename $$page) || exit 1; \
	done

audit:        ## Vulnerable or outdated dependencies (needs network)
	uv run pip-audit --skip-editable
	uv run python tools/dependency_check.py

check: lint typecheck layers design security ai docs test   ## Everything CI runs

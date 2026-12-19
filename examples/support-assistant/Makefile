.PHONY: install format lint typecheck test layers design security ai frameworks docs docs-outline docs-render eval audit check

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

test:         ## Unit + integration (Claude SDK against a mock transport) + API
	uv run pytest

layers:       ## Business logic never imports the LLM SDK or the web framework
	uv run lint-imports

design:       ## SOLID / design-pattern checks
	uv run python tools/design_check.py src

security:
	uv run python tools/security_check.py src

ai:           ## LLM-code checks: timeouts, model ids, unbounded loops, stop_reason...
	uv run python tools/ai_check.py src

eval:         ## Golden dataset, offline model; fails below the pass-rate threshold
	APP_LLM_PROVIDER=offline uv run support-assistant eval --min-pass-rate 0.9

eval-live:    ## Same dataset against Claude (needs `ant auth login` or ANTHROPIC_API_KEY; costs money)
	APP_LLM_PROVIDER=anthropic uv run support-assistant eval --min-pass-rate 0.9

frameworks:   ## SQLAlchemy 2.x, Pydantic v2, LangChain/LangGraph 1.x, ADK 2.x usage; no-op without them
	uv run python tools/framework_check.py src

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

check: lint typecheck layers design security ai frameworks docs test eval   ## Everything CI runs

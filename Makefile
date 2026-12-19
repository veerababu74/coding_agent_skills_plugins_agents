.PHONY: check hooks example sync-tools
check: hooks example   ## Everything CI runs

hooks:      ## Lint, type-check and test the hook scripts and logging asset
	uv run ruff format --check .
	uv run ruff check .
	uv run mypy
	uv run pytest -q

example:    ## Full gate on every reference implementation
	cd examples/order-pricing && uv sync && $(MAKE) check
	cd examples/support-assistant && uv sync && $(MAKE) check
	cd examples/agent-frameworks && uv sync && $(MAKE) check

TOOLS := design_check security_check dependency_check ai_check framework_check module_docs
TEMPLATE := plugins/python-craft/skills/python-scaffold/assets/project-template
sync-tools: ## Copy the checkers into the examples and the scaffold template
	for t in $(TOOLS); do \
		cp plugins/python-craft/hooks/scripts/$$t.py examples/order-pricing/tools/$$t.py; \
		cp plugins/python-craft/hooks/scripts/$$t.py examples/support-assistant/tools/$$t.py; \
		cp plugins/python-craft/hooks/scripts/$$t.py examples/agent-frameworks/tools/$$t.py; \
		cp plugins/python-craft/hooks/scripts/$$t.py $(TEMPLATE)/tools/$$t.py.tmpl; \
	done

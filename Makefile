.PHONY: evals check hooks example sync-tools plugins
check: hooks example   ## Everything CI runs

hooks:      ## Lint, type-check and test the hook scripts and logging asset
	uv run ruff format --check .
	uv run ruff check .
	uv run mypy
	uv run pytest -q
	uv run python scripts/build_plugins.py --check

evals:      ## Run the skill evals (costs API usage; see plugins/claude-code/evals/README.md)
	claude plugin eval plugins/claude-code --trust-plugin --no-publish --scaffold --allow-tools Write Edit

plugins:    ## Rebuild the Cursor and GitHub Copilot plugins and all marketplace files
	uv run python scripts/build_plugins.py

example:    ## Full gate on every reference implementation
	cd examples/order-pricing && uv sync && $(MAKE) check
	cd examples/support-assistant && uv sync && $(MAKE) check
	cd examples/agent-frameworks && uv sync && $(MAKE) check

TOOLS := design_check security_check dependency_check ai_check framework_check module_docs
TEMPLATE := plugins/claude-code/skills/python-scaffold/assets/project-template
sync-tools: plugins ## Copy the checkers into the examples, the scaffold template and the plugins
	for t in $(TOOLS); do \
		cp plugins/claude-code/hooks/scripts/$$t.py examples/order-pricing/tools/$$t.py; \
		cp plugins/claude-code/hooks/scripts/$$t.py examples/support-assistant/tools/$$t.py; \
		cp plugins/claude-code/hooks/scripts/$$t.py examples/agent-frameworks/tools/$$t.py; \
		cp plugins/claude-code/hooks/scripts/$$t.py $(TEMPLATE)/tools/$$t.py.tmpl; \
	done

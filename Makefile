.PHONY: check hooks example
check: hooks example   ## Everything CI runs

hooks:      ## Lint, type-check and test the hook scripts and logging asset
	uv run ruff format --check .
	uv run ruff check .
	uv run mypy
	uv run pytest -q

example:    ## Full gate on the reference implementation
	cd examples/order-pricing && uv sync && $(MAKE) check

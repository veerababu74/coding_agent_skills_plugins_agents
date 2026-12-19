# CLAUDE.md

@AGENTS.md

## Claude Code specifics
- Design first: `python-architect` for multi-module features, `api-designer` for new or changed
  endpoints.
- After significant changes, run `python-reviewer` (and `api-reviewer` for HTTP code,
  `security-auditor` for auth/payments/uploads) before reporting done.
- Use `test-engineer` for missing tests, `docs-writer` for documentation passes (docstrings and
  the `docs/modules/` pages with Mermaid diagrams) and `debugger` for failures and tracebacks.
- Use `data-architect` before adding tables or changing a schema (SQLAlchemy models,
  indexes, Alembic migrations).
- Use `quality-fixer` (or the `/python-fix` skill) when asked to fix or clean up existing code.
- For LLM, RAG or agent features: `ai-architect` designs or reviews; `eval-engineer` builds the
  eval set and compares prompt/model changes; `prompt-engineer` turns requirements into a
  versioned prompt with eval cases. Call Claude through the official `anthropic` SDK
  behind a `ChatModel` port (see the `python-llm-apps` and `claude-api` skills).
- Hooks run automatically. Ruff (incl. security rules), the design check, the security check,
  the AI check (PCA codes), the framework check (PCF codes: SQLAlchemy, Pydantic, LangChain,
  LangGraph, ADK, asyncio) and the secret scan check every edit; editing
  pyproject.toml/requirements triggers a live PyPI version and vulnerability check. Fix what
  they report immediately. Protected files (.env, keys, lock files, committed migrations) and
  destructive shell commands are blocked; choose the safe alternative they suggest. A final
  gate (ruff, mypy, pytest, design, security, AI, frameworks, missing tests, module docs, dependencies)
  runs when you finish; if it fails, keep working.

# CLAUDE.md

@AGENTS.md

## Claude Code specifics
- Design first: `python-architect` for multi-module features, `api-designer` for new or changed
  endpoints.
- After significant changes, run `python-reviewer` (and `api-reviewer` for HTTP code,
  `security-auditor` for auth/payments/uploads) before reporting done.
- Use `test-engineer` for missing tests, `docs-writer` for documentation passes and `debugger`
  for failures and tracebacks.
- Hooks run automatically. Ruff and the secret scan check every edit; fix what they report
  immediately. Protected files (.env, keys, lock files, committed migrations) and destructive
  shell commands are blocked; choose the safe alternative they suggest. A final ruff + mypy +
  pytest gate runs when you finish; if it fails, keep working until it passes.

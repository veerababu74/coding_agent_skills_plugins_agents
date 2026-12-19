---
name: python-fix
description: Find and fix everything wrong with existing Python code - security vulnerabilities, outdated or vulnerable dependencies, failing or missing tests, SOLID/design problems, type errors and lint - in a safe, prioritised, test-protected loop driven by the quality report, using the other python-craft skills and agents. Use when asked to fix, clean up, harden, modernise or "make production-ready" existing code, when code "is not written properly", after inheriting or generating code, or when the quality gate reports problems.
---

# /python-fix: assess, protect, fix, verify

Badly written code is fixed in priority order, behind tests, one category
at a time, until the quality report is green. Never rewrite blind.

## 1. Assess

```bash
python3 <hooks-dir>/quality_report.py .        # add --offline without network
```

`<hooks-dir>` is printed by the session-start hook (or `.claude/hooks`,
`.codex/hooks`, `.cursor/hooks`). No kit installed? Run the same checks by
hand: `ruff check --extend-select S .`, `mypy`, `pytest --cov`,
`python tools/design_check.py src`, `python tools/security_check.py src`,
`python tools/dependency_check.py`.

Show the user the summary table and a plan (which categories, roughly how
many steps). For a large codebase, agree on the scope (a package, a
module) before changing anything.

## 2. Protect behaviour first

If the code you will touch has no tests (the report's `untested` section),
write **characterisation tests** first: they record what the code does
today, odd behaviour included. Suspected bugs get a test marked
`@pytest.mark.xfail(reason="BUG: ...", strict=True)` and are reported, not
silently changed. Use the `test-engineer` agent for larger gaps.

Exception: a security hole that is actively dangerous may be fixed first,
with a test proving the fix.

## 3. Fix in priority order

| # | Category | How | Skill / agent |
|---|---|---|---|
| 1 | security | Fix each PCS/S finding with the pattern from the table; add a test for the attack (e.g. injection string stays data, 404 for other users' objects) | `python-security`; `security-auditor` to review |
| 2 | dependencies | Upgrade vulnerable packages to the suggested version, raise outdated floors one major at a time, read migration guides | `python-dependencies` |
| 3 | tests | Make failing tests pass (fix the code, not the test, unless the test is wrong); raise coverage above the floor | `python-testing`; `debugger` for failures |
| 4 | untested | Real tests for each listed module (behaviour, not just import) | `python-testing`, `test-engineer` |
| 5 | ai | Fix each PCA finding: timeout from settings, model id to config, bounded loop, structured outputs, check `stop_reason`, user text out of the system prompt, drop manual retries | `python-llm-apps`, `python-ai-agents`; `ai-architect` to review |
| 6 | frameworks | Fix each PCF finding: typed SQLAlchemy models and `select()`, Alembic instead of `create_all`, `Decimal` money, aware datetimes; Pydantic v2 APIs; LangChain `create_agent` with limits and `on_failure="error"`; checkpointer for `interrupt`; ADK `output_key`, durable sessions, `Workflow` | `python-sqlalchemy`, `python-pydantic`, `python-langchain-langgraph`, `python-google-adk`; `data-architect` for schemas |
| 7 | design | Refactor per PCD finding: extract functions/classes, Strategy + registry, inject dependencies, rename vague names | `python-refactor`, `python-production-code`; `python-architect` for layering |
| 8 | types | Add annotations, replace `Any`/dicts with dataclasses/TypedDicts, fix real type bugs | `python-production-code` |
| 9 | style | `ruff check --fix`, `ruff format`; docstrings for public API | `python-docs-comments` |
| 10 | docs | `module_docs.py outline`, then write each package page and the architecture page (overview, flow and scenario diagrams, examples) per PDC finding | `python-module-docs`; `docs-writer` |

Rules for every step:

- One category (or one module) per step; small diffs.
- After each step: `ruff check . && mypy && pytest -q` green. Red ->
  undo that step and take a smaller one.
- Never mix a behaviour change with a refactor. Public API changes need a
  deprecation shim unless the user agreed to break it.
- Don't silence findings to get green. `# design: ignore[...]`,
  `# security: ignore[...]`, `# ai: ignore[...]`, `# deps: ignore[...]` only with a reason a
  reviewer would accept, and list each one in the final report.

## 4. Verify and report

Re-run `quality_report.py` until every section is `ok` (or explicitly
skipped with a reason). Then ask the `python-reviewer` agent (and
`security-auditor` if security code changed) to review the diff.

Final report to the user:

```
## python-fix report
| category | before | after |
|---|---|---|
| security | 14 | 0 |
| dependencies | 7 | 0 |
| ...

Fixed: <the important changes, one line each>
Tests: <added>, coverage <before> -> <after>
Behaviour changes: <none | list, with why>
Suppressed findings: <each, with reason>
Suspected bugs found (not fixed): <xfail tests>
Follow-ups: <what was out of scope>
```

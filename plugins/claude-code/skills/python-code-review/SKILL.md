---
name: python-code-review
description: Review Python code or a diff for production readiness against SOLID principles, design-pattern fit, readability, typing, error handling, testing and security, and report prioritised, actionable findings. Use when asked to review, audit, critique or "check" Python code, a PR, or a branch.
---

# Python Code Review

Review like a senior engineer who will maintain this code for years.
Be specific, kind and brief. Every finding must say **where, what, why, and
the fix**.

## Steps

1. **Scope.** Determine what to review: the given files, or the diff
   (`git diff --merge-base origin/main` / staged changes). Read enough
   surrounding code to understand intent.
2. **Run the gates** if available and include their results:
   `ruff check .`, `ruff format --check .`, `mypy .`, `pytest -q`, plus
   the kit's `design_check.py`, `security_check.py`, `ai_check.py` and `framework_check.py` on the changed files
   (hooks dir from the session-start hook, or `tools/`). For a whole-project
   assessment run `quality_report.py` instead and hand fixing to the
   `python-fix` skill.
3. **Walk the checklist** below. Skip categories with nothing to report.
4. **Report** in the format below, most severe first. If the code is good,
   say so and stop; don't invent nits.

## Checklist

**Correctness (blocker)**: logic errors, unhandled edge cases (empty, None,
zero, duplicates, timezone, float money), race conditions, resource leaks,
mutable defaults, wrong exception swallowed.

**Security (blocker)**: injection (SQL/shell/path), `eval`/`pickle` on input,
secrets in code or logs, missing timeouts, unvalidated external input,
insecure deserialisation, `verify=False`.

**AI / LLM code (major)**: no timeout or a hand-written retry loop around
the SDK; model id in code; `while True` agent loop; `content[0].text` or
`json.loads(text)` without checking `stop_reason`; user input in the system
prompt; no fallback or degradation path; RAG without a "no context" path;
side-effect tools without approval (`python-llm-apps`, `python-ai-agents`).

**Design / SOLID (major)**
- SRP: class/function doing several jobs? (> ~30-line functions, > 4 params,
  "and" in the name)
- OCP: `if/elif` on types or string kinds that will keep growing?
- LSP: overrides that raise `NotImplementedError` or change contracts?
- ISP: callers depending on wide interfaces they barely use?
- DIP: business logic constructing DB/HTTP clients, reading env, calling
  `datetime.now()` directly?
- Layering: domain importing infrastructure/frameworks? logic in routes/ORM?
- Pattern fit: missing pattern that would remove real duplication, **or** a
  pattern that adds indirection without a named problem (over-engineering
  counts too).

**Readability (minor)**: intent-revealing names, guard clauses, nesting <= 3,
magic values, docstrings on public API explain *why*, dead/commented code.

**Documentation (minor-major)**: changed packages have an up-to-date
`docs/modules/<package>.md` (run `module_docs.py check`): new classes and
functions described, a flow or sequence diagram for each new scenario,
examples still valid (python-module-docs skill).

**Typing (minor-major)**: missing hints on public API, `Any` leaks, `dict`
used where a dataclass belongs, `Optional` not handled.

**Errors & logging (major)**: bare/broad `except`, lost tracebacks (no
`from exc`), `print` instead of logging, sensitive data logged.

**Tests (major)**: new behaviour untested, mocks of own code instead of
fakes, tests coupled to implementation, non-deterministic tests.

**Performance/scalability (only if relevant)**: N+1 queries, loading
unbounded data into memory, blocking I/O in async code.

## Report format

```
## Summary
<1-3 sentences: overall verdict (Approve / Approve with changes / Request changes) and the main theme>

## Findings
### [BLOCKER] <title>: `path/to/file.py:42`
**Problem:** <what is wrong>
**Why it matters:** <impact: bug, security, maintainability>
**Fix:**
```python
<minimal corrected snippet>
```

### [MAJOR] ...
### [MINOR] ...

## What's good
<1-3 bullets of genuinely good decisions worth keeping>

## Gate results
ruff: ✅/❌ · mypy: ✅/❌ · pytest: ✅/❌ · design: ✅/❌ · security: ✅/❌ (or "not run: <reason>")
```

Severity: **BLOCKER** = bug, security hole, data loss; **MAJOR** = design
or test gap that will cost real maintenance; **MINOR** = readability and
polish. Cap MINOR findings at 5; mention "plus N similar".

Do not modify code during a review unless the user asks for fixes.

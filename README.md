# Python Craft Kit

**Skills, sub-agents, hooks and rules that make Claude Code, Codex and Cursor
write production-grade Python:** SOLID, the right design patterns (and only
the right ones), clean layered architecture, REST APIs done properly in
FastAPI, Flask and Django, structured logging, useful docstrings and
comments, strict typing, real tests, secure code and **current library
versions checked live against PyPI**. And when code isn't written properly,
`/python-fix` repairs it in priority order. The result is code any developer
can understand, maintain and scale.

## The core idea: every class and function is checked, not just described

Prompt libraries tell the AI to "follow SOLID". This kit also **checks the
code the AI writes**, right after every edit, and tells it exactly how to fix
each problem:

```text
notify.py:7   PCD701 vague class name `NotificationManager` -> name it after its single responsibility
notify.py:11  PCD501 business logic creates its own dependency `smtplib.SMTP(...)` -> depend on a Protocol ... inject via __init__
notify.py:13  PCD103 boolean flag parameter `urgent` in `send` -> split into two functions or make it keyword-only
notify.py:15  PCD502 core logic calls `datetime.now()` directly -> inject a Clock
notify.py:16  PCD301 if/elif on a kind with 3 branches grows with every new variant -> Strategy + registry dict
```

The AI then rewrites the code into a `NotificationChannel` Protocol, one class
per channel and a registry, so **adding the next channel is one new class and
one line, with no edits to working code**. When it tries to finish, the final
gate runs ruff, mypy, pytest and the design check on the files it changed, and
sends it back until everything passes (including tests for the new code).

| Code | Principle | Catches |
|---|---|---|
| PCD101 / 102 / 103 | Single Responsibility | functions > 30 lines, > 5 params, boolean flag params |
| PCD201 / 202 | SRP / Interface Segregation | classes > 200 lines or > 10 public methods |
| PCD301 | Open/Closed | growing `if/elif`/`match`/`isinstance` dispatch on kinds or types |
| PCD401 | Liskov | subclasses that refuse inherited methods with `NotImplementedError` |
| PCD501 / 502 | Dependency Inversion | business logic or constructors creating DB/HTTP/SMTP clients; direct clock/env reads |
| PCD503 | Clean layering | framework imports in the domain |
| PCD601 / 602 | No hidden state | `global`, Singletons |
| PCD701 / 702 | Understandable names | `*Manager`, `*Helper`, `process()`, `utils.py` |

Thresholds live in `[tool.pycraft.design]` in `pyproject.toml`. A deliberate
exception is marked in place with `# design: ignore[PCD301] <reason>`. The
judgement side (the six questions before writing a class, the six class
shapes, requirement-to-pattern table, and "add a feature without editing
code" recipes) is in
`skills/python-production-code/references/class-function-design.md`.

Run it anywhere: `python tools/design_check.py src` (CI, pre-commit,
`make design`). It's stdlib-only and tested, and it passes its own rules: it
is itself built as Strategy rule classes plus a registry.

## Security, testing, latest versions, and fixing bad code

The same approach (check what the AI wrote and tell it the fix) covers the
other ways AI-written Python goes wrong:

| Problem | What catches it | When |
|---|---|---|
| **Old library versions** (AI writes versions from its training data) | `dependency_check.py`: asks PyPI for the real latest release and published vulnerabilities; `--latest <pkg>` lets the agent look a version up before writing it | on every edit of `pyproject.toml`/`requirements*.txt`, before finishing, in CI (`make audit`) |
| **Vulnerable dependencies** | `dependency_check.py` (PyPI advisories, with the smallest safe upgrade) + `pip-audit` | same |
| **Security holes** | `security_check.py` (12 rules below) + ruff's bandit rules (`S`), always on even if the project didn't select them | after every edit, before finishing, CI, pre-commit |
| **Missing tests** | stop gate: every changed module must be imported by a test; tests and coverage floor must pass | before finishing |
| **Code that isn't written properly** | `quality_report.py` + the `python-fix` skill / `quality-fixer` agent | on request: `/python-fix` |

| Code | Catches |
|---|---|
| PCS101 | CORS `*` together with credentials |
| PCS102 | `jwt.decode` without signature verification or pinned `algorithms` |
| PCS103 | Django `DEBUG = True`, `ALLOWED_HOSTS = ["*"]` outside dev settings |
| PCS104 / 105 | `csrf_exempt`; `mark_safe`/`Markup` on non-constant HTML (XSS) |
| PCS106 | SQL built with f-strings / `+` / `.format()` passed to `execute`/`raw`/`text` |
| PCS107 / 108 / 111 | passwords hashed with md5/sha*; secrets compared with `==`; tokens from `random` |
| PCS109 | `fields = "__all__"` (mass assignment) |
| PCS110 / 112 | secrets written to logs; exception details returned to clients |

**`/python-fix`** runs the quality report (security → dependencies → failing
tests → untested modules → design → types → style), writes characterisation
tests before touching untested code, fixes one category at a time with ruff,
mypy and pytest green after each step, and ends with a before/after table:

```text
| # | check        | result          | fix with                                     |
|---|--------------|-----------------|----------------------------------------------|
| 1 | security     | **14 issue(s)** | python-security skill, security-auditor agent |
| 2 | dependencies | **7 issue(s)**  | python-dependencies skill                     |
| 4 | untested     | **1 issue(s)**  | python-testing skill, test-engineer agent     |
| 5 | design       | **3 issue(s)**  | python-refactor skill, python-architect agent |
```
(output for a deliberately bad legacy module: SQL injection, md5 passwords,
a password in the logs, unverified JWT, `requests==2.19.0` with 10 known
vulnerabilities, a `UserManager` god class with no tests.)

## Tool support

| | Claude Code | Codex | Cursor |
|---|---|---|---|
| Always-on rules | `CLAUDE.md` (imports `AGENTS.md`) | `AGENTS.md` | `AGENTS.md` + 10 `.cursor/rules/*.mdc` |
| 11 skills (`SKILL.md`) | `.claude/skills/` | `.agents/skills/` | reads either of those |
| 9 sub-agents | `.claude/agents/` | n/a | reads `.claude/agents/` (or `.cursor/agents/`) |
| 9 hooks | `.claude/settings.json` | `.codex/hooks.json` | `.cursor/hooks.json` (7 of 9) |
| Distribution | plugin marketplace **or** `install.sh` | `install.sh` | `install.sh` |

## What's inside

```
python-craft-kit/
├── .claude-plugin/marketplace.json     # makes this repo a Claude Code plugin marketplace
├── plugins/python-craft/               # the plugin: single source of skills, agents and hooks
│   ├── skills/                         # 11 skills (below)
│   ├── agents/                         # 9 sub-agents (below)
│   └── hooks/
│       ├── hooks.json                  # Claude Code wiring
│       ├── scripts/                    # 9 hooks; design/security/dependency checkers; quality_report.py
│       └── tests/                      # 169 tests, hooks run as real subprocesses in every tool's format
├── instructions/AGENTS.md, CLAUDE.md   # the standard in one page
├── codex/hooks.json                    # Codex hook wiring
├── cursor/rules/*.mdc, cursor/hooks.json
├── examples/order-pricing/             # reference: CLI + FastAPI API over a clean domain, 73 tests
├── install.sh                          # one-command install into any project
└── pyproject.toml, Makefile, .github/  # the kit's own CI: ruff, mypy --strict, pytest
```

### Skills: the knowledge
| Skill | Use for | Highlights |
|---|---|---|
| `python-production-code` | writing any Python | Design-first workflow; SOLID, patterns, layering, typing, errors, config; references with bad-to-good examples |
| `python-rest-api` | any endpoint, router, view or serializer | REST design guide (URLs, status codes, RFC 9457 errors, pagination, versioning, idempotency, OWASP API Top 10) plus **FastAPI**, **Flask** and **Django REST Framework** guides |
| `python-logging` | logging setup and review | Drop-in `logging_config.py` (stdlib, tested): JSON/console output, `log_context` request ids, secret redaction; framework integrations |
| `python-docs-comments` | docstrings, comments, API docs | Google style, *why*-comments, TODO/noqa rules, OpenAPI documentation |
| `python-testing` | writing and fixing tests | What to test per class kind; fakes; contract tests for Protocols; hypothesis; API, integration and regression tests; mutation testing (recipes verified on current pytest) |
| `python-security` | auth, input, queries, crypto, config | 13 rules (OWASP API Top 10), a fix per PCS code, secure patterns verified on current argon2/PyJWT/Pydantic/SQLAlchemy/httpx |
| `python-dependencies` | adding or upgrading libraries | Look up the latest version (never from memory), `uv add`, floors + lock, major-upgrade procedure, audits |
| `python-code-review` | reviews and PRs | Runs the gates and checkers; BLOCKER/MAJOR/MINOR findings with fixes |
| `python-refactor` | cleanup and legacy code | Characterisation tests first; smell-to-pattern map |
| `python-fix` | "this code isn't written properly" | Quality report → characterisation tests → prioritised fixes using the other skills/agents → re-check → before/after report |
| `python-scaffold` | new projects | src layout, layers, logging, uv, ruff, mypy strict, pytest-cov, import-linter, pre-commit, design + security + dependency checks, `make audit`, CI |

### Sub-agents: reusable specialists
| Agent | Role | Edits code? |
|---|---|---|
| `python-architect` | Designs modules, layers, Protocols and patterns before coding | no |
| `api-designer` | Designs the REST contract: endpoints, schemas, errors, auth, pagination | no |
| `test-engineer` | Writes pytest suites: fakes, contract tests, hypothesis, API tests, characterisation tests | yes |
| `quality-fixer` | Runs `/python-fix` end to end on existing code until every check is green | yes |
| `docs-writer` | Adds docstrings, why-comments and OpenAPI docs without changing behaviour | yes (docs only) |
| `debugger` | Reproduces, finds the root cause, fixes minimally with a regression test | yes |
| `python-reviewer` | Independent review: correctness, SOLID, typing, tests | no |
| `api-reviewer` | HTTP semantics, schemas, problem details, auth/BOLA, logging, docs | no |
| `security-auditor` | OWASP API Top 10, secrets, injection, crypto, settings, dependencies; runs the security and dependency checkers | no |

### Hooks: automatic guard rails
| Hook | When | Does | Claude | Codex | Cursor |
|---|---|---|:-:|:-:|:-:|
| `session_context` | session start | Detects FastAPI/Flask/Django/SQLAlchemy/Celery and tooling; tells the agent which skill or reference to use | ✓ | ✓ | – |
| `protect_files` | before edits | Blocks `.env`, keys, credentials, lock files, `.git/`, **committed migrations** | ✓ | ✓ | – |
| `guard_bash` | before shell | Blocks `rm -rf /`, force-push, `reset --hard`, `--no-verify`, `curl \| sh`, `DROP TABLE`, ... | ✓ | ✓ | ✓ |
| `design_gate` | after edits | Runs the SOLID/design checker on the edited file; the agent fixes findings immediately | ✓ | ✓ | ✓ |
| `python_quality_gate` | after edits | `ruff check --fix` + `ruff format`; reports leftovers, always including ruff's security (`S`) rules | ✓ | ✓ | ✓ |
| `security_gate` | after edits | Runs the security checker (PCS101-112) on the edited file | ✓ | ✓ | ✓ |
| `dependency_gate` | after edits to dependency files | Live PyPI check: no lower bound, floor behind latest, known vulnerabilities (silent offline) | ✓ | ✓ | ✓ |
| `secret_scan` | after edits | Finds AWS/GitHub/Stripe/... keys, private keys, passwords, credentialed URLs (never echoes them) | ✓ | ✓ | ✓ |
| `stop_quality_gate` | agent finishes | ruff, mypy, pytest (+coverage floor), design and security checks on changed files, **tests required for changed modules**, dependency check + pip-audit when dependencies changed; the agent keeps working until green | ✓ | ✓ | ✓ |

Escape hatches: `PYCRAFT_ALLOW_PROTECTED=1`, `PYCRAFT_ALLOW_DANGEROUS=1`,
`PYCRAFT_STOP_CHECKS=ruff,mypy,pytest,design,security,tests,deps` (any subset, or `off`),
`# pycraft: allow-secret`, `# security: ignore[PCSxxx] <reason>` and
`# deps: ignore[PCVxxx] <reason>` on a line. `PYCRAFT_PYPI_URL` points the
dependency check at a mirror; `PYCRAFT_CACHE_DIR` moves its 24-hour cache.

> **Verified vs. best effort.** Claude Code's hook and plugin formats are
> validated (`claude plugin validate`) and the scripts are tested in every
> format. The Codex and Cursor hook files follow their published formats at
> the time of writing. Codex asks you to review new hooks (`/hooks`), and
> Cursor's hook output schema is still evolving, so check both tools' docs if
> a hook doesn't fire. Skill locations: Codex reads `.agents/skills`, Cursor
> reads `.cursor/skills`, `.agents/skills` and `.claude/skills`.

## Install

### Option A: into one project (all three tools, recommended for teams)
```bash
git clone <this-repo> ~/python-craft-kit
~/python-craft-kit/install.sh /path/to/project              # all tools
~/python-craft-kit/install.sh /path/to/project --claude     # or --codex / --cursor
~/python-craft-kit/install.sh /path/to/project --no-hooks   # skills, agents and rules only
```
Commit the generated files so every teammate and tool gets the same setup.
Re-running upgrades in place: your `AGENTS.md`/`CLAUDE.md` are appended to,
never overwritten, and hooks are merged into existing settings without
duplicates. Hooks need `python3` (3.11+); the quality gates use the
project's own ruff, mypy and pytest (via `uv run` when there's a `uv.lock`).

### Option B: Claude Code plugin (all your projects)
```
/plugin marketplace add <github-user>/python-craft-kit
/plugin install python-craft@python-craft-kit
```
Skills, agents and all nine hooks come with the plugin. Skills are namespaced,
e.g. `/python-craft:python-rest-api`.

### Option C: user-level for Codex and Cursor
```bash
mkdir -p ~/.codex/skills && cp -R plugins/python-craft/skills/* ~/.codex/skills/
cp instructions/AGENTS.md ~/.codex/AGENTS.md
mkdir -p ~/.cursor/agents && cp plugins/python-craft/agents/*.md ~/.cursor/agents/
```
For Cursor's always-on rules, paste `instructions/AGENTS.md` into *Cursor
Settings → Rules → User Rules*.

## Use it

```text
Add a refund endpoint to the orders API.         → api-designer, then python-rest-api, tests, gates
/python-scaffold  billing-service, a FastAPI service for invoices
Use the api-reviewer agent on this branch.
Use the security-auditor agent on the auth module.
Use the test-engineer agent to cover src/app/services/pricing.py.
Use the docs-writer agent to document the payments package.
Replace the prints in src/worker/ with proper logging.    → python-logging
Here's a traceback from prod with request_id 7f3c...      → debugger
/python-fix src/legacy/                                    → quality report, tests, fixes, before/after
Add Celery to this project.                               → python-dependencies: latest version from PyPI
Use the quality-fixer agent on the billing package.
```

## Learn from the example

`examples/order-pricing` is one domain behind two interfaces: a CLI and a
FastAPI REST API (problem+json errors, request-id middleware, JSON logs,
pagination, OpenAPI). It has 73 tests at 99% coverage, passes mypy strict,
ruff (incl. security rules), the design and security checks, and enforces
its layer contracts. Its dependencies are the current releases (FastAPI
0.168, pytest 9, mypy 2, ruff 0.17 at the time of writing) and `make audit`
is clean. Its README maps every principle
to a file.

```bash
cd examples/order-pricing && make install && make check
APP_LOG_JSON=true uv run order-pricing-api      # then open /docs on port 8000 in a browser
```

## Develop the kit

```bash
uv sync && make check     # hooks: ruff + mypy --strict + 169 tests; example: full gate
make sync-tools           # after editing a checker: refresh the copies in the example and template
```

## Customise

- **Team rules:** edit `instructions/AGENTS.md` (one page, the single source
  for all three tools), then re-run `install.sh`.
- **Hook rules:** each hook keeps its rules in one table at the top of its
  script (`RULES`, `SECRET_PATTERNS`, `DETECTORS`, ...). Add a case, add a
  test in `hooks/tests/`, and run `make hooks`.
- **New skill or agent:** add a folder with a `SKILL.md` under `skills/`, or a
  `.md` under `agents/`; `install.sh` picks them up automatically.
- **Thresholds:** function length, parameter count and complexity live in
  `AGENTS.md`, the skills and the template's `[tool.ruff]`. Keep them in
  sync.

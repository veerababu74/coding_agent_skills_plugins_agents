# Python Craft Kit

**Skills, sub-agents, hooks and rules that make Claude Code, Cursor, GitHub
Copilot and Codex write production-grade Python:** SOLID, the right design patterns (and only
the right ones), clean layered architecture, REST APIs done properly in
FastAPI, Flask and Django, structured logging, useful docstrings and
comments, strict typing, real tests, secure code and **current library
versions checked live against PyPI**. It also covers **AI features**: LLM
calls, RAG and agents with fallbacks, tracing, monitoring and evals. And when
code isn't written properly, `/python-fix` repairs it in priority order. The
same checkers run as **pre-commit hooks and a GitHub Action**, so code written
by people is held to the same standard. The result is code any developer can
understand, maintain and scale. MIT licensed.

## Install from a marketplace (quick start)

A **marketplace** is a catalog of plugins that an AI tool can browse and
install from. This repository is a marketplace, `python-craft-kit`, with one
plugin, `python-craft`. Each tool gets its **own** plugin, built for that
tool's formats:

| Tool | Marketplace file | Plugin folder | What you get |
|---|---|---|---|
| Claude Code | `.claude-plugin/marketplace.json` | `plugins/claude-code/` (+ optional `plugins/claude-code-panel/`) | 23 skills, 13 agents, 12 hooks, off/lite/full modes, mode panel |
| Cursor | `.cursor-plugin/marketplace.json` | `plugins/cursor/` | 23 skills, 13 agents, 16 rules, 9 hooks |
| GitHub Copilot | `.github/plugin/marketplace.json` | `plugins/github-copilot/` | 23 skills, 13 agents, 11 hooks |

Each tool reads only its own marketplace file, so it can't pick up a plugin
built for another tool. Every plugin installs under the same id:
`python-craft@python-craft-kit` (plugin name, then marketplace name).

All three need `python3` 3.11 or newer for the hooks. The quality gates use
your project's own `ruff`, `mypy` and `pytest`.

### Claude Code

Inside Claude Code:

```text
/plugin marketplace add veerababu74/coding_agent_skills_plugins_agents
/plugin install python-craft@python-craft-kit
```

Or from a terminal:

```bash
claude plugin marketplace add veerababu74/coding_agent_skills_plugins_agents
claude plugin install python-craft@python-craft-kit
```

Check it: `/plugin` lists it, `/agents` shows the 13 agents, `/hooks` shows
the hooks. Plugin skills are namespaced, e.g. `/python-craft:python-fix`.
Update later with `/plugin marketplace update python-craft-kit`.

### GitHub Copilot

**Copilot CLI:**

```bash
copilot plugin marketplace add veerababu74/coding_agent_skills_plugins_agents
copilot plugin install python-craft@python-craft-kit
```

Check it with `copilot plugin list`, then in a session run `/skills list`
and `/agent`. Update with `copilot plugin update python-craft`.

**VS Code:**

1. Open the Command Palette and run **Chat: Manage Plugin Marketplaces**.
2. Select **Add Marketplace...** and enter `veerababu74/coding_agent_skills_plugins_agents`.
3. Open **Customize** in the Chat panel, search for `python-craft`, then
   select **Install**.

VS Code supports Copilot hooks only in part, so some checks may not run
there. The Copilot cloud agent doesn't install plugins: use
`install.sh --copilot` (below) to commit the skills, agents and hooks into
the repository's `.github/` folder instead.

### Cursor

Cursor lists plugins from GitHub repositories in its marketplace after
Cursor reviews them. Until this plugin is listed, use one of these:

- **Team marketplace** (Cursor Teams and Enterprise): an admin adds
  `https://github.com/veerababu74/coding_agent_skills_plugins_agents` as a team marketplace. Team members then install
  `python-craft` from the marketplace panel in Cursor.
- **Local plugin** (anyone, today):

  ```bash
  git clone https://github.com/veerababu74/coding_agent_skills_plugins_agents.git ~/python-craft-kit
  mkdir -p ~/.cursor/plugins/local
  cp -R ~/python-craft-kit/plugins/cursor ~/.cursor/plugins/local/python-craft
  ```

  Then reload Cursor (*Developer: Reload Window*). Check *Cursor Settings* →
  **Rules**, **Skills** and **Hooks**.
- **Per project:** `install.sh --cursor` (below).

The exact Cursor menu names change between versions; see
[Cursor's plugin docs](https://cursor.com/docs/plugins) if a step looks
different.

### Plugin or installer?

| | Marketplace plugin | `install.sh` |
|---|---|---|
| Installs into | your user settings: every project on your machine | one project's folder |
| Best for | yourself, across all your projects | a team: commit the files, everyone gets the same setup |
| Updates | one command in the tool | re-run `install.sh` |

New to all this? [GUIDE.md](GUIDE.md) explains what marketplaces, plugins,
skills, agents and hooks are, and how to build your own.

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
tests → untested modules → AI → design → types → style), writes characterisation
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

## AI features: LLM apps, RAG and agents that survive production

LLM calls fail in more ways than normal APIs: they time out, get rate
limited, go down, refuse, stop mid-sentence, and return untrusted text.
Agents add new ways: looping forever, wrong tool arguments, unapproved
actions. Five skills, two agents, a checker and a runnable reference cover
it:

| Need | Skill | What you get |
|---|---|---|
| Any code that calls an LLM | `python-llm-apps` | `ChatModel` port + adapters; config-driven models; timeouts and SDK retries; fallback chain, circuit breaker, graceful degradation; Claude server-side refusal fallback; `stop_reason` handling; structured outputs; prompt-injection defence; when to use LangGraph, LlamaIndex, Pydantic AI, DSPy |
| Search-and-answer over documents | `python-rag` | chunking, hybrid BM25 + vector search with RRF, relevance floors, tenant filters, "I don't know" without a model call, validated citations |
| Tool-using agents | `python-ai-agents` | bounded loop (step, token, time budgets), `is_error` tool results, approval + idempotency for side effects, capped tool output, checkpointing |
| Tracing and monitoring | `python-ai-observability` | OpenTelemetry spans (yours + the Anthropic SDK's), latency/token/cost/refusal/fallback metrics, privacy-safe content modes, dashboards and SLO alerts |
| Proving a change is better | `python-ai-evals` | JSONL golden sets, deterministic graders first, calibrated LLM judges, RAG and agent metrics, CI pass-rate gates |

Failure will happen, so the reference adds a defence at each layer:

```
request -> SDK retries (429/5xx/timeouts, backoff)
        -> circuit breaker per model (stop calling a model that keeps failing)
        -> fallback chain (claude-opus-5-5 -> claude-sonnet-5-5 -> ...)
        -> server-side refusal fallback (Claude)
        -> graceful degradation (best passages, labelled DEGRADED) instead of an error page
```

`ai_check.py` runs after every edit and flags the mechanical mistakes:

| Code | What it catches |
|---|---|
| PCA101 | LLM client without an explicit `timeout` |
| PCA102 | model id hard-coded outside config / composition root |
| PCA103 | unbounded agent loop (`while True`, `while ... stop_reason`) |
| PCA104 | `json.loads` on model text (use structured outputs) |
| PCA105 | `content[0].text` without checking `stop_reason` / block type |
| PCA106 | user input formatted into the system prompt (prompt injection) |
| PCA107 | hand-written retry loop on top of SDK retries |

Agents: `ai-architect` designs and reviews AI features; `eval-engineer` builds
eval sets and compares prompt or model changes. The reference
`examples/support-assistant` (RAG + bounded agent + FastAPI) runs offline
with a deterministic model, calls Claude through the official `anthropic`
SDK when configured, and is tested against the real SDK with a mock
transport: 129 tests, 97% coverage, offline eval gate in `make check`.

## Prompts from requirements

`python-prompt-design` and the `prompt-engineer` agent turn a request into
a production prompt in four steps: a **brief** (task, audience, untrusted
inputs, output, quality bar, constraints with reasons, hard cases), a
**draft** (role, context the model can't know, the goal, constraints with
their "because", data in escaped XML tags, structured outputs, varied
examples), **eval cases** written with the prompt, and a **versioned
template** changed only when evals improve. `references/prompt-patterns.md`
has templates for classification, extraction, RAG, summarisation, agents,
tool descriptions, LLM judges and a prompt-generator feature.

## Module documentation with Mermaid diagrams

Every package gets `docs/modules/<package>.md` and the application gets
`docs/architecture.md`. `module_docs.py outline` generates the parts code can
tell (module list, API tables with every class, method and function, a class
diagram with Protocol implementations and dependencies, the package graph)
and refreshes them after every change without touching hand-written text.
The `python-module-docs` skill and `docs-writer` agent add the overview, a
flowchart of how it works, a sequence diagram per scenario (happy path,
invalid input, dependency failures, retries and fallbacks, limits), state
diagrams and runnable examples. `module_docs.py check` runs in the stop hook:

| Code | What it catches |
|---|---|
| PDC101 | package without a docs page |
| PDC102 | public class, function or method not documented |
| PDC103 | no hand-written flow or sequence diagram |
| PDC104 | malformed Mermaid (unknown type, unclosed `alt`/`loop`, unquoted `()` labels...) |
| PDC105 | Python example that doesn't parse |
| PDC106 | documented symbol that no longer exists |
| PDC107 | missing section (Overview, Public API, How it works, Connections, Examples) |
| PDC108 | several packages but no architecture page |
| PDC109 | `TODO(docs)` placeholder left |
| PDC110 | generated section out of date with the code |

All three examples ship complete docs (`examples/*/docs/`): 23 pages, 123 diagrams
rendered with mermaid-cli, and every Python example runs. `make docs-render`
renders a project's diagrams when Node is available.

## Data layer, Pydantic and agent frameworks

Five skills teach the current, production way to use the libraries most
projects lean on, each verified against the latest release:

- **`python-sqlalchemy`** (SQLAlchemy 2.x + Alembic): typed `Mapped[...]`
  models with a naming convention, `Numeric`/`Decimal` money, UTC
  timestamps, database constraints, `lazy="raise"` relationships, optimistic
  locking, one session per unit of work, repositories that map rows to domain
  objects, migrations with a drift check, and one contract test suite run
  against every repository implementation.
- **`python-pydantic`** (v2): Pydantic at the edges only, strict and frozen
  input models, reusable `Annotated` types, validators, discriminated unions,
  settings with `SecretStr`, and error output that never echoes input.
- **`python-langchain-langgraph`** (LangChain 1.x, LangGraph 1.x):
  `create_agent` with middleware (call limits, retries that raise instead of
  hiding the error, fallback model, PII redaction, human approval),
  JSON-safe graph state, retry and timeout policies, checkpointers,
  `interrupt` + `Command(resume=...)`, fan-out with `Send`.
- **`python-google-adk`** (ADK 2.x): `LlmAgent` with `output_schema` and
  `output_key`, `Workflow` graphs instead of the deprecated
  Sequential/Parallel/Loop agents, `retry_config`, error callbacks,
  `max_llm_calls`, durable sessions.
- **`python-async`** (asyncio, Python 3.11+): when async pays off at all,
  `TaskGroup` structured concurrency, `asyncio.timeout` deadlines,
  cancellation that propagates, semaphores and bounded queues, background
  tasks that are not garbage-collected, `to_thread` for sync libraries, async
  httpx and SQLAlchemy, graceful shutdown, and tests for the failure paths.

The `data-architect` agent designs and reviews schemas. `framework_check.py`
runs after every edit:

| Codes | What they catch |
|---|---|
| PCF101-107 | untyped `Column` models, `session.query()`, `declarative_base()`, `create_all()` outside tests, float money columns, naive `DateTime`, `lazy="dynamic"` |
| PCF201-205 | Pydantic v1 APIs: `class Config`, `@validator`/`@root_validator`, `.dict()`/`parse_obj`, `pydantic.BaseSettings`, v1 config keys (`orm_mode`...) |
| PCF301-305 | removed LangChain 0.x APIs (chains, memory, `AgentExecutor`), deprecated `create_react_agent`, retry middleware that hides the error, agents without a call limit, `interrupt()` without a checkpointer |
| PCF401-403 | ADK `output_schema` without `output_key`, in-memory runners/sessions in production code, deprecated Sequential/Parallel/Loop agents |
| PCF501-505 | asyncio: blocking calls in `async def` (`time.sleep`, `requests`, `subprocess.run`), dropped `create_task` results, swallowed `CancelledError`, `get_event_loop()`, `requests` without `timeout=` |

Two references show it working: `examples/order-pricing` now stores orders
in SQLAlchemy with Alembic migrations (the same contract tests run against
the memory, JSON and SQL repositories), and `examples/agent-frameworks`
implements one ticket-triage use case on LangChain, LangGraph and Google ADK
behind a single port, with fallbacks, human review, durable sessions and
offline tests that drive the real framework code with fake models.

## Check code written by people too: pre-commit and GitHub Action

The AI hooks only see code an AI writes. The same four checkers (design,
security, AI/LLM, frameworks) also run on every commit and every pull
request, whoever wrote the code. They are stdlib-only Python 3.11+, so
nothing is installed. Configure or silence rules in `[tool.pycraft.*]` in
your `pyproject.toml`, or per line with `# design: ignore[CODE]`,
`# security: ignore[CODE]`, `# ai: ignore[CODE]` or `# frameworks: ignore[CODE]`.

**pre-commit** (`.pre-commit-config.yaml` in your project):

```yaml
repos:
  - repo: https://github.com/veerababu74/coding_agent_skills_plugins_agents
    rev: v1.7.0
    hooks:
      - id: python-craft-design
      - id: python-craft-security
      - id: python-craft-ai
      - id: python-craft-frameworks
```

Then `pre-commit install`. Tests and `migrations/` are skipped.

**GitHub Action** (`.github/workflows/python-craft.yml`): findings appear as
annotations on the pull request's changed lines, and the job fails when
there are any.

```yaml
name: python-craft
on: [pull_request]
jobs:
  check:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
      - uses: veerababu74/coding_agent_skills_plugins_agents@v1.7.0
        with:
          paths: src                       # default: .
          checks: design security ai frameworks
```

## New to skills, agents and hooks?

Read [GUIDE.md](GUIDE.md): what instructions, skills, agents, hooks, plugins
and marketplaces are and how they work, how to use this kit in Claude Code,
Cursor and GitHub Copilot, and how to build your own, step by step.

## Tool support

| | Claude Code | Cursor | GitHub Copilot | Codex |
|---|---|---|---|---|
| Always-on rules | `CLAUDE.md` (imports `AGENTS.md`) | `AGENTS.md` + 15 `.cursor/rules/*.mdc` | `AGENTS.md` | `AGENTS.md` |
| 23 skills (`SKILL.md`) | `.claude/skills/` | `.cursor/skills/` | `.github/skills/` (also reads `.claude/skills/`) | `.agents/skills/` |
| 13 sub-agents | `.claude/agents/` | `.cursor/agents/` | `.github/agents/*.agent.md` | n/a |
| Hooks | 11, `.claude/settings.json` | 9 of 11, `.cursor/hooks.json` | 11, `.github/hooks/*.json` | 11, `.codex/hooks.json` |
| Marketplace plugin | `plugins/claude-code` | `plugins/cursor` | `plugins/github-copilot` | n/a |
| Per-project install | `install.sh --claude` | `install.sh --cursor` | `install.sh --copilot` | `install.sh --codex` |

## What's inside

```
python-craft-kit/
├── .claude-plugin/marketplace.json     # Claude Code marketplace  -> plugins/claude-code
├── .cursor-plugin/marketplace.json     # Cursor marketplace       -> plugins/cursor
├── .github/plugin/marketplace.json     # GitHub Copilot marketplace -> plugins/github-copilot
├── plugins/
│   ├── claude-code/                    # THE SOURCE: edit skills, agents and hooks here
│   │   ├── .claude-plugin/plugin.json
│   │   ├── skills/                     # 23 skills (below)
│   │   ├── agents/                     # 13 sub-agents (below)
│   │   └── hooks/
│   │       ├── hooks.json              # Claude Code wiring
│   │       ├── scripts/                # 12 hooks; design/security/dependency/AI/framework/docs checkers
│   │       └── tests/                  # 306 tests, hooks run as real subprocesses in every tool's format
│   ├── cursor/                         # generated: .cursor-plugin/plugin.json, skills, agents, rules, hooks
│   └── github-copilot/                 # generated: plugin.json, skills, *.agent.md, hooks
├── scripts/build_plugins.py            # builds plugins/cursor and plugins/github-copilot (`make plugins`)
├── instructions/AGENTS.md, CLAUDE.md   # the standard in one page
├── codex/hooks.json                    # Codex hook wiring
├── cursor/rules/*.mdc, cursor/hooks.json  # Cursor rules and hook wiring (source for plugins/cursor)
├── examples/order-pricing/             # reference: CLI + FastAPI + SQLAlchemy/Alembic over a clean domain, 95 tests
├── examples/support-assistant/         # reference: RAG + agent with fallbacks, tracing, evals, 129 tests
├── examples/agent-frameworks/          # reference: one use case on LangChain, LangGraph and Google ADK, 60 tests
├── install.sh                          # per-project install for Claude Code, Cursor, Copilot, Codex
├── .pre-commit-hooks.yaml, action.yml  # the checkers as pre-commit hooks and a GitHub Action
├── plugins/claude-code/evals/          # skill evals for `claude plugin eval` (`make evals`)
├── LICENSE                             # MIT
└── pyproject.toml, Makefile, .github/  # the kit's own CI: ruff, mypy --strict, pytest
```

### Skills: the knowledge
| Skill | Use for | Highlights |
|---|---|---|
| `python-production-code` | writing any Python | Design-first workflow; SOLID, patterns, layering, typing, errors, config; references with bad-to-good examples |
| `python-rest-api` | any endpoint, router, view or serializer | REST design guide (URLs, status codes, RFC 9457 errors, pagination, versioning, idempotency, OWASP API Top 10) plus **FastAPI**, **Flask** and **Django REST Framework** guides |
| `python-logging` | logging setup and review | Drop-in `logging_config.py` (stdlib, tested): JSON/console output, `log_context` request ids, secret redaction; framework integrations |
| `python-docs-comments` | docstrings, comments, API docs | Google style, *why*-comments, TODO/noqa rules, OpenAPI documentation |
| `python-module-docs` | documenting modules and applications | A page per package (API, how it works, connections, examples), Mermaid class/flow/sequence-per-scenario/state diagrams, architecture page; generator + PDC checks |
| `python-testing` | writing and fixing tests | What to test per class kind; fakes; contract tests for Protocols; hypothesis; API, integration and regression tests; mutation testing (recipes verified on current pytest) |
| `python-security` | auth, input, queries, crypto, config | 13 rules (OWASP API Top 10), a fix per PCS code, secure patterns verified on current argon2/PyJWT/Pydantic/SQLAlchemy/httpx |
| `python-dependencies` | adding or upgrading libraries | Look up the latest version (never from memory), `uv add`, floors + lock, major-upgrade procedure, audits |
| `python-code-review` | reviews and PRs | Runs the gates and checkers; BLOCKER/MAJOR/MINOR findings with fixes |
| `python-refactor` | cleanup and legacy code | Characterisation tests first; smell-to-pattern map |
| `python-fix` | "this code isn't written properly" | Quality report → characterisation tests → prioritised fixes using the other skills/agents → re-check → before/after report |
| `python-llm-apps` | any code that calls an LLM | Port + adapters, timeouts, SDK retries, fallback chain, circuit breaker, degradation, refusal fallback, `stop_reason`, structured outputs, prompt injection, AI framework choice; tested recipes |
| `python-rag` | document Q&A, knowledge bases | Chunking, hybrid search + RRF, relevance floors, tenant filters, "I don't know", citations, RAG evals |
| `python-ai-agents` | tool-using agents | Bounded loop, strict idempotent tools, approvals, `is_error` results, checkpoints, multi-agent only when it pays |
| `python-ai-observability` | tracing and monitoring AI | OpenTelemetry GenAI spans, SDK spans, latency/token/cost/refusal/fallback metrics, privacy, alerts |
| `python-ai-evals` | proving changes are better | Golden JSONL sets, deterministic graders, calibrated judges, CI gates, offline vs online |
| `python-prompt-design` | writing or fixing prompts | Requirements brief, context with reasons, data in tags, structured outputs, varied examples, eval cases, versioning; templates per task type |
| `python-sqlalchemy` | database models and repositories | SQLAlchemy 2.x typed models, naming conventions, UTC timestamps, constraints, `lazy="raise"`, optimistic locking, sessions and units of work, repositories behind ports, Alembic migrations with drift checks, contract tests on a real database |
| `python-pydantic` | schemas, validation, settings | Pydantic v2 at the edges only, strict and frozen models, validators vs. domain rules, aliases, discriminated unions, `TypeAdapter`, pydantic-settings with `SecretStr`, safe error output |
| `python-langchain-langgraph` | LangChain agents and LangGraph workflows | `create_agent` + middleware (retries that raise, fallbacks, call limits, PII, human approval), structured output, JSON-safe graph state, retry/timeout policies, `interrupt` + checkpointers, `Send` fan-out, adapters behind your ports |
| `python-google-adk` | Google ADK agents | `LlmAgent` with `output_schema` and `output_key`, `Workflow` graphs (sequence, routing, fan-out), retry config, error callbacks, `max_llm_calls`, durable `DatabaseSessionService`, tests with a fake model |
| `python-async` | async code and concurrency | Decide if async pays; `TaskGroup`, `asyncio.timeout`, cancellation, semaphores and queues, background tasks, `to_thread`, async httpx/SQLAlchemy/LLM clients, shutdown, testing failure paths |
| `python-scaffold` | new projects | src layout, layers, logging, uv, ruff, mypy strict, pytest-cov, import-linter, pre-commit, design + security + dependency checks, `make audit`, CI |

### Sub-agents: reusable specialists
| Agent | Role | Edits code? |
|---|---|---|
| `python-architect` | Designs modules, layers, Protocols and patterns before coding | no |
| `api-designer` | Designs the REST contract: endpoints, schemas, errors, auth, pagination | no |
| `test-engineer` | Writes pytest suites: fakes, contract tests, hypothesis, API tests, characterisation tests | yes |
| `quality-fixer` | Runs `/python-fix` end to end on existing code until every check is green | yes |
| `docs-writer` | Docstrings, why-comments, OpenAPI docs, and module/architecture pages with Mermaid diagrams, without changing behaviour | yes (docs only) |
| `debugger` | Reproduces, finds the root cause, fixes minimally with a regression test | yes |
| `python-reviewer` | Independent review: correctness, SOLID, typing, tests | no |
| `api-reviewer` | HTTP semantics, schemas, problem details, auth/BOLA, logging, docs | no |
| `ai-architect` | Designs and reviews LLM/RAG/agent features: tier, ports, fallbacks, safety, tracing, evals, framework choice | no |
| `eval-engineer` | Builds eval sets and graders; compares prompt or model changes with pass rates and cost | yes |
| `prompt-engineer` | Turns requirements into a versioned prompt with examples and eval cases; iterates on pass rates | yes |
| `data-architect` | Designs SQLAlchemy models, constraints, indexes, transactions, repositories and migrations; reviews data layers | no |
| `security-auditor` | OWASP API Top 10, secrets, injection, crypto, settings, dependencies; runs the security and dependency checkers | no |

### Modes: off, lite, full

Choose how much Python Craft does, per project or for all your projects:

| Mode | What runs |
|---|---|
| `off` | Only the safety guards: protected files and dangerous shell commands are still blocked |
| `lite` | Safety guards, session hints, and ruff, security and secret checks after each edit |
| `full` (default) | Everything: a skill must be loaded before the first Python edit, every check after each edit, and the final quality gate |

Switch in Claude Code with **`/python-craft:mode off`**, `lite`, `full` or
`status` (add `--all-projects` to change your default). With a per-project
install the command is `/python-craft-mode`. The mode is saved in
`.claude/python-craft.json` (project) or `~/.claude/python-craft.json`
(user), and the `PYCRAFT_MODE` environment variable overrides both. The same
files and variable work for Cursor, Copilot and Codex hooks.

**Prefer buttons?** Install the optional panel, a bar above the prompt with
**Off / Lite / Full** buttons, the current mode and where it comes from, the
skill loaded this session and the last check result:

```text
/plugin install python-craft-panel@python-craft-kit
```

**Why `full` blocks the first Python edit.** Claude loads a skill only when
it decides your request needs one, and it often starts coding without it. In
`full` mode the `skill_gate` hook stops the first `.py` edit of a session
until a python-craft skill is loaded, and names the one that fits the file
(`api/` -> `python-rest-api`, `models.py` -> `python-sqlalchemy`,
`async def` -> `python-async`...). Claude loads it and retries on its own. In
the evals, a skill then loaded in 15 of 15 runs. Turn just this check off with
`PYCRAFT_SKILL_GATE=off`.

### Hooks: automatic guard rails
| Hook | When | Does | Claude | Codex | Cursor | Copilot |
|---|---|---|:-:|:-:|:-:|:-:|
| `session_context` | session start | Detects FastAPI/Flask/Django/SQLAlchemy/Celery, AI libraries (anthropic, openai, LangChain/LangGraph, LlamaIndex, vector stores...) and tooling; tells the agent which skill or reference to use | ✓ | ✓ | – | ✓ |
| `skill_gate` | before the first Python edit | Blocks it until a python-craft skill is loaded, and names the skill that fits the file (full mode only) | ✓ | – | – | – |
| `protect_files` | before edits | Blocks `.env`, keys, credentials, lock files, `.git/`, **committed migrations** | ✓ | ✓ | – | ✓ |
| `guard_bash` | before shell | Blocks `rm -rf /`, force-push, `reset --hard`, `--no-verify`, `curl \| sh`, `DROP TABLE`, ... | ✓ | ✓ | ✓ | ✓ |
| `design_gate` | after edits | Runs the SOLID/design checker on the edited file; the agent fixes findings immediately | ✓ | ✓ | ✓ | ✓ |
| `python_quality_gate` | after edits | `ruff check --fix` + `ruff format`; reports leftovers, always including ruff's security (`S`) rules | ✓ | ✓ | ✓ | ✓ |
| `security_gate` | after edits | Runs the security checker (PCS101-112) on the edited file | ✓ | ✓ | ✓ | ✓ |
| `ai_gate` | after edits | Runs the AI/LLM checker (PCA101-107) on the edited file | ✓ | ✓ | ✓ | ✓ |
| `framework_gate` | after edits | Runs the framework checker (SQLAlchemy, Pydantic, LangChain/LangGraph, ADK: PCF101-403) on the edited file | ✓ | ✓ | ✓ | ✓ |
| `dependency_gate` | after edits to dependency files | Live PyPI check: no lower bound, floor behind latest, known vulnerabilities (silent offline) | ✓ | ✓ | ✓ | ✓ |
| `secret_scan` | after edits | Finds AWS/GitHub/Stripe/... keys, private keys, passwords, credentialed URLs (never echoes them) | ✓ | ✓ | ✓ | ✓ |
| `stop_quality_gate` | agent finishes | ruff, mypy, pytest (+coverage floor), design, security, AI and framework checks on changed files, **tests required for changed modules**, **module docs for changed packages**, dependency check + pip-audit when dependencies changed; the agent keeps working until green | ✓ | ✓ | ✓ | ✓ |

Escape hatches: `PYCRAFT_ALLOW_PROTECTED=1`, `PYCRAFT_ALLOW_DANGEROUS=1`,
`PYCRAFT_STOP_CHECKS=ruff,mypy,pytest,design,security,ai,frameworks,tests,docs,deps` (any subset, or `off`),
`# pycraft: allow-secret`, `# security: ignore[PCSxxx] <reason>`, `# ai: ignore[PCAxxx] <reason>`, `# frameworks: ignore[PCFxxx] <reason>` and
`# deps: ignore[PCVxxx] <reason>` on a line. `PYCRAFT_PYPI_URL` points the
dependency check at a mirror; `PYCRAFT_CACHE_DIR` moves its 24-hour cache.

> **Verified vs. best effort.**
> - **Claude Code:** the marketplace passes `claude plugin validate`, and
>   installing from it loads all 23 skills, 13 agents and the hooks.
> - **GitHub Copilot:** the real Copilot CLI adds the marketplace and installs
>   the plugin. The hook commands are tested the way Copilot runs them (JSON
>   in, `permissionDecision` / `additionalContext` / `decision` out). They
>   haven't been run inside a live Copilot session. They're `bash` commands,
>   so on Windows use WSL.
> - **Cursor:** the plugin follows the layout of Cursor's official plugin
>   template, and the hook commands are tested with `CURSOR_PLUGIN_ROOT`. Not
>   yet tested inside Cursor itself.
> - **Codex:** asks you to review new hooks (`/hooks`).
>
> Check each tool's docs if a hook doesn't fire; these formats change often.

## Install

### Option A: from a marketplace (each developer, all their projects)

See [Install from a marketplace](#install-from-a-marketplace-quick-start) above.

### Option B: into one project (recommended for teams)
```bash
git clone https://github.com/veerababu74/coding_agent_skills_plugins_agents.git ~/python-craft-kit
~/python-craft-kit/install.sh /path/to/project              # all tools
~/python-craft-kit/install.sh /path/to/project --claude     # or --cursor / --copilot / --codex
~/python-craft-kit/install.sh /path/to/project --no-hooks   # skills, agents and rules only
```
Commit the generated files so every teammate and tool gets the same setup.
Re-running upgrades in place: your `AGENTS.md`/`CLAUDE.md` are appended to,
never overwritten, and hooks are merged into existing settings without
duplicates. Hooks need `python3` (3.11+); the quality gates use the
project's own ruff, mypy and pytest (via `uv run` when there's a `uv.lock`).

`--copilot` writes `.github/skills/`, `.github/agents/*.agent.md` and
`.github/hooks/python-craft.json`, which Copilot CLI and the Copilot cloud
agent read from the repository.

### Option C: user-level for Codex and Cursor, without a plugin
```bash
mkdir -p ~/.codex/skills && cp -R plugins/claude-code/skills/* ~/.codex/skills/
cp instructions/AGENTS.md ~/.codex/AGENTS.md
mkdir -p ~/.cursor/agents && cp plugins/claude-code/agents/*.md ~/.cursor/agents/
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
Add a "chat with our docs" endpoint using Claude.          → ai-architect, python-rag, python-llm-apps
Our agent sometimes loops and costs too much.              → python-ai-agents (budgets), python-ai-observability
Is the new prompt better than the old one?                 → eval-engineer, python-ai-evals
Write a prompt that triages support emails into teams.     → prompt-engineer, python-prompt-design
Document the billing package with diagrams.                → docs-writer, python-module-docs
Add an invoices table with line items.                     → data-architect, python-sqlalchemy, Alembic
Build the ticket router as a LangGraph workflow.           → ai-architect, python-langchain-langgraph
Move our agent to Google ADK with durable sessions.        → python-google-adk, python-pydantic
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

`examples/support-assistant` is the AI reference: RAG with hybrid search and
citations, a bounded tool-using agent, a fallback chain with circuit
breakers and graceful degradation, Claude's server-side refusal fallback,
OpenTelemetry tracing and cost metrics, and an eval harness that gates
`make check`. It runs offline by default; set `APP_LLM_PROVIDER=anthropic`
after `ant auth login` (or with `ANTHROPIC_API_KEY`) to use Claude.

```bash
cd examples/support-assistant && make install && make check
uv run support-assistant ask "How long does a refund take?"
uv run support-assistant eval
```

## Develop the kit

```bash
uv sync && make check     # kit: ruff + mypy --strict + 306 tests + plugin drift check; all examples: full gate
make plugins              # after editing skills, agents or hooks: rebuild the Cursor and Copilot plugins
make sync-tools           # after editing a checker: refresh the examples, the template and the plugins
make evals                # run the skill evals (uses API credits; see plugins/claude-code/evals/README.md)
```

**Skill evals.** `plugins/claude-code/evals/` holds real tasks for
`claude plugin eval` (SQLAlchemy models, Pydantic schemas, async downloads, a
REST endpoint, fixing SQL injection), each in a small starter project. Claude
writes the files; regexes check them and an LLM judges the code. Each case
runs with and without the plugin, and a grader records whether the right
skill loaded. Check the cases without spending anything:
`claude plugin eval plugins/claude-code --max-cost-usd 0 --runs 1 --no-publish --trust-plugin --scaffold --allow-tools Write Edit`.

**Keep descriptions short.** Every skill and agent description is loaded into
every session. Keep each to one or two sentences: what it does plus
"Use when..." with the trigger words. Check the cost with
`claude plugin details python-craft@python-craft-kit` (v1.7 cut the always-on
cost from about 6,000 to about 2,650 tokens).

## Customise

- **Team rules:** edit `instructions/AGENTS.md` (one page, the single source
  for every tool), then re-run `install.sh`.
- **Hook rules:** each hook keeps its rules in one table at the top of its
  script (`RULES`, `SECRET_PATTERNS`, `DETECTORS`, ...). Add a case, add a
  test in `hooks/tests/`, and run `make hooks`.
- **New skill or agent:** add a folder with a `SKILL.md` under
  `plugins/claude-code/skills/`, or a `.md` under `plugins/claude-code/agents/`,
  then run `make plugins` so the Cursor and Copilot plugins get it too.
  `install.sh` picks them up automatically.
- **Publishing a new version:** raise `version` in
  `plugins/claude-code/.claude-plugin/plugin.json`, run `make plugins` (every
  manifest and marketplace file takes the version from there), commit and push.
  Users then update from their tool.
- **Thresholds:** function length, parameter count and complexity live in
  `AGENTS.md`, the skills and the template's `[tool.ruff]`. Keep them in
  sync.

## License

MIT. See [LICENSE](LICENSE).

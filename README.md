# Python Craft Kit

**Skills, agents, rules and hooks that make Claude Code, Codex and Cursor write
production-grade Python:** SOLID, the right design patterns (and only the
right ones), clean layered architecture, strict typing and real tests. The
result is code any developer can understand, maintain and scale.

One standard, packaged natively for each tool:

| | Claude Code | Codex | Cursor |
|---|---|---|---|
| Always-on rules | `CLAUDE.md` (imports `AGENTS.md`) | `AGENTS.md` | `AGENTS.md` + `.cursor/rules/*.mdc` |
| Skills (`SKILL.md`) | `.claude/skills/` | `.agents/skills/` | reads either of those |
| Sub-agents | `python-architect`, `python-reviewer` | n/a | n/a |
| Auto quality gate | ruff format + lint after every edit (hook) | n/a | n/a |
| Distribution | plugin marketplace **or** `install.sh` | `install.sh` | `install.sh` |

## What's inside

```
python-craft-kit/
├── .claude-plugin/marketplace.json      # makes this repo a Claude Code plugin marketplace
├── plugins/python-craft/                # the Claude Code plugin (single source of the skills)
│   ├── skills/
│   │   ├── python-production-code/      # write code: workflow + rules
│   │   │   └── references/              # solid.md, design-patterns.md, architecture.md, testing.md
│   │   ├── python-code-review/          # severity-ranked review with fixes
│   │   ├── python-refactor/             # safe, test-protected refactoring playbook
│   │   └── python-scaffold/             # new project from a verified template
│   ├── agents/                          # python-architect (design first), python-reviewer
│   └── hooks/                           # PostToolUse: ruff format + lint, feeds errors back to Claude
├── instructions/
│   ├── AGENTS.md                        # the standard in one page (Codex, Cursor, Claude Code)
│   └── CLAUDE.md                        # imports AGENTS.md + Claude-specific tips
├── cursor/rules/                        # 5 scoped Cursor rules (.mdc)
├── examples/order-pricing/              # reference implementation: every rule in real code
└── install.sh                           # one-command install into any project
```

### The skills
| Skill | Triggers on | Does |
|---|---|---|
| `python-production-code` | writing or changing any Python | Design-first workflow; SOLID, pattern, typing, error, logging and config rules; runs ruff, mypy and pytest before finishing |
| `python-code-review` | "review", "audit", "check this PR" | Runs the gates, then BLOCKER/MAJOR/MINOR findings, each with `file:line` and a fix |
| `python-refactor` | "refactor", "clean up", "decouple" | Characterisation tests, then small verified steps, using a smell-to-pattern map |
| `python-scaffold` | "new project/service/package" | src layout, layers, composition root, uv, ruff, mypy strict, pytest-cov, import-linter, pre-commit, CI |

### The tooling it sets up
`uv` · `ruff` (≈20 rule families incl. complexity ≤ 10, security, docstrings,
no `print`) · `mypy --strict` · `pytest` + coverage ≥ 85% · `import-linter`
(enforces that layers point inward) · `pre-commit` · GitHub Actions.

## Install

### Option A: into one project (all three tools, recommended for teams)
```bash
git clone <this-repo> ~/python-craft-kit
~/python-craft-kit/install.sh /path/to/your/project            # all tools
~/python-craft-kit/install.sh /path/to/your/project --claude   # or --codex / --cursor
```
Commit the generated files so every teammate and every tool gets the same
rules. Re-running updates the kit. Your existing `AGENTS.md`/`CLAUDE.md` are
appended to, never overwritten, and the hook is merged into an existing
`.claude/settings.json`.

### Option B: Claude Code plugin (all your projects)
Push this folder to a GitHub repo, then in Claude Code:
```
/plugin marketplace add <github-user>/python-craft-kit
/plugin install python-craft@python-craft-kit
```
(Locally: `/plugin marketplace add /path/to/python-craft-kit`.) Skills are then
namespaced, e.g. `/python-craft:python-code-review`.

### Option C: user-level for Codex and Cursor (all your projects)
```bash
mkdir -p ~/.codex/skills && cp -R plugins/python-craft/skills/* ~/.codex/skills/
cp instructions/AGENTS.md ~/.codex/AGENTS.md          # Codex global instructions
```
Cursor also reads skills from `~/.codex/skills` and `~/.claude/skills`. For
always-on rules, paste `instructions/AGENTS.md` into *Cursor Settings → Rules →
User Rules*.

> Skill folder locations are still settling across tools. Codex documents
> `.agents/skills` (repo) and `~/.codex/skills` (user); Cursor documents
> `.cursor/skills`, `.agents/skills`, `.claude/skills` and `.codex/skills`. If a
> skill doesn't show up, check the tool's current docs.

## Use it

Skills load automatically when the task matches, or you can call them by name.

```text
Add a refund feature to the orders module.            → design, code + tests, gates
/python-scaffold  billing-service, a REST API for invoices
/python-code-review  the changes on this branch
/python-refactor  src/app/services/report.py: it's 600 lines
Use the python-architect agent to design a notification system (email, SMS, push).
```

In Cursor, `python-core` and `python-testing` attach automatically to `.py`
and test files. The architecture and pattern rules load when relevant, and you
can type `@python-review` for a review.

## Learn from the example

`examples/order-pricing` is a small service that applies every rule:
Strategy + Registry (discounts), Repository (in-memory/JSON), Observer
(events), Command, ports and adapters, and a composition root. It has 38
tests, 99% coverage, and passes mypy strict, ruff and the layer contracts. Its
README maps each SOLID principle to the file that shows it.

```bash
cd examples/order-pricing && make install && make check
```

## Customise

- **Team rules:** edit `instructions/AGENTS.md` (one page, the single source for
  all three tools), then re-run `install.sh`.
- **Thresholds:** function length, parameter count and complexity live in
  `AGENTS.md`, the skills and the template's `[tool.ruff]` section. Keep them
  in sync.
- **Stack choices:** swap the frozen-dataclass settings for `pydantic-settings`,
  or add FastAPI/SQLAlchemy adapters under `infrastructure/`. The domain stays
  untouched.
- **New skills:** add a folder with a `SKILL.md` under
  `plugins/python-craft/skills/` and add its name to `SKILLS` in `install.sh`.

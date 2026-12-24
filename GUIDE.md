# The Beginner's Guide to Python Craft Kit

This guide assumes you have never used AI coding tools beyond chatting. By the
end you will know:

1. What **instructions**, **skills**, **agents**, **hooks**, **plugins** and
   **marketplaces** are, why they exist and how they work inside the tool.
2. How to install and use this kit in **Claude Code**, **Cursor** and
   **GitHub Copilot**, from a marketplace or per project.
3. How to build **your own** skill, agent, hook, rule, plugin and
   marketplace, step by step.

Read it top to bottom once. After that, use the table of contents to jump
back to what you need.

- [Part 1: The problem this kit solves](#part-1-the-problem-this-kit-solves)
- [Part 2: The five building blocks](#part-2-the-five-building-blocks)
- [Part 3: How they work together on one request](#part-3-how-they-work-together-on-one-request)
- [Part 4: What is inside this kit](#part-4-what-is-inside-this-kit)
- [Part 5: Install and use it](#part-5-install-and-use-it)
- [Part 6: Everyday use, with example prompts](#part-6-everyday-use-with-example-prompts)
- [Part 7: Build your own](#part-7-build-your-own)
- [Part 8: Troubleshooting](#part-8-troubleshooting)
- [Part 9: Glossary](#part-9-glossary)

---

## Part 1: The problem this kit solves

An AI coding assistant is like a very fast new developer who joined your team
this morning. It knows Python well, but:

- **It doesn't know your rules.** It doesn't know you want SOLID design, typed
  code, tests with every change, or Pydantic only at the edges.
- **Its memory is out of date.** It learned from code written months or years
  ago, so it often writes old APIs: `session.query()` from SQLAlchemy 1.x,
  `@validator` from Pydantic v1, `AgentExecutor` from old LangChain.
- **It forgets.** Each new chat starts from zero.
- **It makes mistakes and doesn't always notice them.** A missing timeout, a
  hard-coded secret or an untested module can slip through.

You could paste a long list of rules into every chat. That's slow, you'll
forget some, and the AI may still ignore them. This kit does it for you,
permanently and automatically, using five building blocks that modern AI
tools understand.

---

## Part 2: The five building blocks

Think of onboarding that new developer:

| Building block | Real-world comparison | When it is used | Who decides |
|---|---|---|---|
| **Instructions** | The team handbook they read on day one | At the start of every chat, always | Always loaded |
| **Skills** | The recipe binders on the shelf | Only when the task needs one | The AI picks one by its description, or you call it |
| **Agents** | Specialist consultants you call in | When a task needs a specialist | The AI or you |
| **Hooks** | The automatic spell-checker and smoke detector | At fixed moments (after every edit, before a command...) | The tool itself. Always runs, the AI can't skip it |
| **Plugins** | The box that ships all of the above together | When you install it | You |

The most important difference: instructions, skills and agents are **advice**
that the AI reads and follows (usually well, not always). Hooks are
**programs** that the tool runs no matter what, so they **guarantee** a check
happens.

### 2.1 Instructions (the always-on rules)

**What it is:** a Markdown file of rules the tool reads at the start of every
conversation.

**Files in this kit:**

| File | Read by |
|---|---|
| `AGENTS.md` | Codex, Cursor, GitHub Copilot and many other tools (an open convention) |
| `CLAUDE.md` | Claude Code. Ours contains `@AGENTS.md`, which pulls in AGENTS.md so the rules live in one place |
| `.cursor/rules/*.mdc` | Cursor. Smaller rule files that can apply only to matching files, e.g. `**/*.py` |

**Why we need it:** these rules must apply to *every* change: layering,
naming, typing, errors, logging, security. You don't want to repeat them.

**How it works inside the tool:** the tool puts the file's text into the
conversation before your first message, as if you had pasted it. That's
also its cost: every line uses part of the AI's working memory (its
*context window*) in every chat. So instructions must be **short and
general**. The details go into skills.

**Example from `AGENTS.md`:**

```markdown
## Pydantic v2
- Pydantic at the edges (API schemas, settings, messages, LLM output); domain objects mapped in
  one function. `model_config = ConfigDict(...)`, `extra="forbid"` on input, `frozen=True`.
```

### 2.2 Skills (knowledge loaded only when needed)

**What it is:** a folder with a `SKILL.md` file. The file starts with a short
header (called *frontmatter*) giving a `name` and a `description`, followed by
the detailed guide. A skill can also hold extra files: longer references,
templates and scripts.

```
python-pydantic/
├── SKILL.md                      # name + description + the main guide
└── references/
    └── pydantic-patterns.md      # deeper recipes, read only when needed
```

```markdown
---
name: python-pydantic
description: Use Pydantic v2 the production way in Python - ... Use when writing
  or reviewing Pydantic models, request/response schemas, settings, or
  structured LLM outputs, or fixing PCF2xx findings.
---

# Pydantic v2
(the full guide follows here)
```

**Why we need it:** this kit has more than 20 detailed guides: REST APIs,
SQLAlchemy, LangGraph, security, testing... Loading all of them into every
chat would fill the AI's memory and make it slower and less focused. Skills
solve this with **progressive disclosure**: load only what the current task
needs.

**How it works inside the tool, in three levels:**

1. **Always:** the tool shows the AI only each skill's `name` and
   `description`, about one paragraph per skill. Cheap.
2. **When relevant:** if your request matches a description ("add a
   Pydantic schema for orders"), the AI opens that `SKILL.md` and reads the
   full guide.
3. **Only if needed:** the guide points to `references/...` files, which the
   AI opens only for the detail it needs.

That's why **the description is the most important line of a skill**. It's
the only text the AI sees when deciding whether to use the skill. It must say
*what* the skill covers and *when* to use it.

You can also call a skill by name, for example `/python-fix src/legacy/` in
Claude Code.

### 2.3 Agents (specialists with their own memory)

**What it is:** also called a *sub-agent*. A Markdown file describing a
specialist: a name, a description of when to use it, which tools it may use,
and a "system prompt" that sets its role and working method.

```markdown
---
name: data-architect
description: Designs and reviews Python data layers with SQLAlchemy 2.x and Alembic ...
  Use before adding tables or changing a schema, or to review existing models,
  queries and migrations.
tools: Read, Grep, Glob, Bash
model: inherit
---

You are a senior backend engineer who has run relational databases in production...
(its step-by-step method and report format follow)
```

**Why we need it:**

- **A clean, focused mind.** An agent runs in its *own* separate
  conversation. It can read 40 files to review a schema, and only its short
  report comes back to your main chat. Your main conversation stays small and
  focused.
- **An independent opinion.** A reviewer that didn't write the code reviews it
  more honestly, the same way a colleague's code review catches what you
  missed.
- **Safe limits.** A reviewer agent gets read-only tools (`Read, Grep, Glob`),
  so it *can't* change your code by accident.

**How it works inside the tool:** the main AI (or you) hands a task to the
agent. The tool starts a fresh conversation with the agent's file as its
instructions and only the listed tools. The agent works, writes a report,
and the main AI reads the report and continues.

**Skill or agent? A rule of thumb:**
- A **skill** is *knowledge* the current AI loads and uses itself.
- An **agent** is a *separate worker* you hand a job to.
- Agents often *use* skills: our `data-architect` agent follows the
  `python-sqlalchemy` skill.

### 2.4 Hooks (automatic guard rails)

**What it is:** a command (in this kit, a small Python script) that the tool
runs **automatically** at a fixed moment, called an *event*:

| Event (Claude Code name) | When | What this kit does there |
|---|---|---|
| `SessionStart` | A chat starts | Detects your libraries (FastAPI, SQLAlchemy, LangGraph...) and tells the AI which skills apply |
| `PreToolUse` | *Before* the AI edits a file or runs a command | Blocks editing `.env`, keys and lock files; blocks `rm -rf /`, force-push, `DROP TABLE` |
| `PostToolUse` | *After* the AI edits a file | Runs ruff, then the design, security, AI, framework and secret checks on that file |
| `Stop` | The AI says "I'm done" | Runs tests, mypy, coverage, missing-tests and docs checks. If anything fails, the AI must keep working |

**Why we need it:** instructions are advice; the AI can forget or skip one.
A hook is a program the tool runs every time, so the check is
**guaranteed**. It also gives the AI instant feedback while it still
remembers what it just wrote, like a spell-checker underlining a typo as you
type.

**How it works inside the tool, step by step:**

1. The AI edits `orders/repository.py`.
2. The tool sees a matching hook (`PostToolUse` for `Write|Edit`) and runs the
   script, passing details of the edit as JSON on its standard input, e.g.
   `{"tool_name": "Edit", "tool_input": {"file_path": "orders/repository.py"}, ...}`.
3. The script checks the file.
4. The script answers with its **exit code**:
   - exit `0`: all good, carry on;
   - exit `2` with a message on standard error: "there's a problem". The tool
     shows that message to the AI, which fixes the code right away.
5. Before an action (`PreToolUse`), exit `2` **blocks** the action. At `Stop`,
   the script prints `{"decision": "block", "reason": "..."}` to make the AI
   keep working.

So a hook never needs to "talk" to the AI directly: it reads JSON and
answers with an exit code and a message. Any language works; this kit uses
Python 3.11+ with no extra packages.

**Example of what the AI sees from a hook:**

```text
Framework check found problems in code you just wrote. Fix them now:
src/orders/models.py:14:5 PCF101 `price = Column(...)` is the untyped 1.x declarative style
  -> `price: Mapped[<type>] = mapped_column(...)`
```

### 2.5 Plugins (the package)

**What it is:** a folder that bundles skills, agents and hooks (and
optionally slash commands and MCP servers) with a small manifest file, so
people can install everything with one command.

```
plugins/claude-code/
├── .claude-plugin/plugin.json    # name, version, description
├── skills/                       # 23 skills
├── agents/                       # 13 agents
└── hooks/hooks.json + scripts/   # 12 hooks
```

**Why we need it:** without a plugin, everyone copies folders by hand and the
copies drift apart. A plugin gives a version number (1.6.0), one-command
install, and one-command upgrade.

**Plugin or installer script?**

| | Plugin | `install.sh` |
|---|---|---|
| Tools | Claude Code, Cursor, GitHub Copilot | Claude Code, Cursor, GitHub Copilot, Codex |
| Where it lives | Your user settings: every project | Inside one project's folder |
| Best for | Just you, across all your projects | A team: commit the files, everyone gets the same setup |

### 2.6 Marketplaces (where plugins are shared)

**What it is:** a catalog of plugins, like an app store, stored as one JSON
file in a Git repository. It lists each plugin's name, description, version
and the folder (its `source`) where the plugin's files are.

```json
{
  "name": "python-craft-kit",
  "owner": { "name": "python-craft-kit maintainers" },
  "plugins": [
    {
      "name": "python-craft",
      "source": "./plugins/claude-code",
      "description": "Production-grade Python ...",
      "version": "1.6.0"
    }
  ]
}
```

**Why we need it:** a plugin on its own is just a folder. A marketplace gives
people one address to add (`veerababu74/coding_agent_skills_plugins_agents`), a list to browse, and versions to update
to. Your team can also run its own private marketplace for internal plugins.

**How it works inside the tool:**

1. **You add the marketplace once**, giving the GitHub repository
   (`owner/repo`), a Git URL or a local folder.
2. **The tool downloads the repository** and reads its marketplace file.
   Each tool looks in its **own** place:

   | Tool | Reads |
   |---|---|
   | Claude Code | `.claude-plugin/marketplace.json` |
   | Cursor | `.cursor-plugin/marketplace.json` |
   | GitHub Copilot | `.github/plugin/marketplace.json` |

3. **You install a plugin by its id**, `PLUGIN@MARKETPLACE`. Both names come
   from the JSON, not from the repository name. Ours is
   `python-craft@python-craft-kit`.
4. **The tool copies the plugin folder** into your user settings and loads
   its skills, agents and hooks in every project.
5. **Updating** re-reads the marketplace and pulls new versions.

**Why this kit has one plugin per tool:** the tools agree on skills (the
same `SKILL.md` folders work everywhere), but not on the rest:

| | Claude Code | Cursor | GitHub Copilot |
|---|---|---|---|
| Plugin manifest | `.claude-plugin/plugin.json` | `.cursor-plugin/plugin.json` | `plugin.json` |
| Agent files | `agents/NAME.md` | `agents/NAME.md` | `agents/NAME.agent.md`, Copilot tool names (`view`, `edit`, `bash`) |
| Rules | — (uses `CLAUDE.md`) | `rules/*.mdc` | — (uses `AGENTS.md`) |
| Hook events | `PostToolUse`, `Stop`... | `afterFileEdit`, `stop`... | `PostToolUse`, `Stop`... (its own JSON format) |
| How a hook talks back | exit code 2 + message | JSON on stdout | JSON on stdout (`additionalContext`, `permissionDecision`) |
| Plugin folder in hook commands | `${CLAUDE_PLUGIN_ROOT}` | `${CURSOR_PLUGIN_ROOT}` | the install folder `~/.copilot/installed-plugins/MARKETPLACE/PLUGIN` (`${PLUGIN_ROOT}` is documented only for MCP and LSP servers) |

So the repository holds three marketplace files, each pointing to its own
plugin folder. `plugins/claude-code` is the source; `scripts/build_plugins.py`
generates `plugins/cursor` and `plugins/github-copilot` from it, so a change
to a skill reaches all three tools with one `make plugins`.

---

## Part 3: How they work together on one request

You type: *"Add an invoices table with line items."*

```mermaid
sequenceDiagram
    autonumber
    actor You
    participant Tool as AI tool (Claude Code / Cursor / Copilot)
    participant AI as The AI model
    participant Hooks as Hook scripts
    participant Agent as data-architect agent

    Tool->>Hooks: SessionStart
    Hooks-->>Tool: "SQLAlchemy project: use python-sqlalchemy skill"
    Tool->>AI: AGENTS.md rules + skill names and descriptions + hook hint
    You->>AI: "Add an invoices table with line items."
    AI->>AI: The python-sqlalchemy description matches, so read its SKILL.md
    AI->>Agent: "Design the invoices schema"
    Agent-->>AI: Models, constraints, indexes, migration plan
    AI->>Tool: Edit src/billing/models.py
    Tool->>Hooks: PostToolUse (ruff, design, security, framework checks)
    alt a check fails
        Hooks-->>AI: "PCF105: money column `total` is a float, use Numeric + Decimal"
        AI->>Tool: Fix the file
        Tool->>Hooks: PostToolUse again
    end
    Hooks-->>Tool: all clear
    AI->>Tool: "Done"
    Tool->>Hooks: Stop (tests, mypy, missing tests, docs)
    alt something is red
        Hooks-->>AI: "No tests for billing/models.py. Keep working."
        AI->>Tool: Write tests, re-run
    end
    AI-->>You: Summary of the change
```

Notice who does what:
- **Instructions** shape the work from the first word.
- A **skill** supplies the detailed know-how only when it's needed.
- An **agent** brings a specialist's focused design.
- **Hooks** catch mistakes immediately and refuse to let unfinished work
  through.

---

## Part 4: What is inside this kit

**23 skills**

| Area | Skills |
|---|---|
| Writing code | `python-production-code` (SOLID, patterns, architecture), `python-refactor`, `python-fix` |
| Web APIs | `python-rest-api` (FastAPI, Flask, Django REST Framework) |
| Data | `python-sqlalchemy` (models, repositories, Alembic), `python-pydantic` |
| Quality | `python-testing`, `python-security`, `python-dependencies`, `python-code-review` |
| Docs and logs | `python-logging`, `python-docs-comments`, `python-module-docs` (Mermaid diagrams) |
| AI features | `python-llm-apps`, `python-rag`, `python-ai-agents`, `python-ai-observability`, `python-ai-evals`, `python-prompt-design` |
| AI frameworks | `python-langchain-langgraph`, `python-google-adk` |
| Concurrency | `python-async` (asyncio, TaskGroup, timeouts, cancellation) |
| New projects | `python-scaffold` |

**13 agents**

- **Designers:** `python-architect`, `api-designer`, `data-architect`, `ai-architect`.
- **Builders:** `test-engineer`, `docs-writer`, `debugger`, `quality-fixer`,
  `eval-engineer`, `prompt-engineer`.
- **Reviewers (read-only):** `python-reviewer`, `api-reviewer`, `security-auditor`.

**12 hooks**

- Session start: `session_context`.
- Before actions: `protect_files`, `guard_bash`, and in Claude Code
  `skill_gate` (a skill must be loaded before the first Python edit).
- After every edit: `python_quality_gate` (ruff), `design_gate`,
  `security_gate`, `ai_gate`, `framework_gate`, `dependency_gate` (live
  PyPI check), `secret_scan`.
- When the AI finishes: `stop_quality_gate`.

**Checkers behind the hooks** (also runnable by hand from `tools/`):

| Checker | Codes | Catches |
|---|---|---|
| `design_check.py` | PCD | SOLID and design problems, long functions, flag parameters, vague names |
| `security_check.py` | PCS | injection, weak crypto, secrets in code, unsafe deserialisation |
| `dependency_check.py` | PCV | missing or outdated version floors, known vulnerabilities |
| `ai_check.py` | PCA | LLM calls without timeouts, unbounded agent loops, prompt injection |
| `framework_check.py` | PCF | old SQLAlchemy, Pydantic v1, removed LangChain APIs, risky ADK setups, asyncio mistakes |
| `module_docs.py` | PDC | missing or out-of-date module docs and diagrams |

---

## Part 5: Install and use it

### Before you start

- **Python 3.11 or newer** available as `python3`. The hooks run with it.
- In your project, the usual tools: `ruff`, `mypy`, `pytest`. The hooks use your
  project's own copies (through `uv run` if you have a `uv.lock`).
- For the per-project install only: the kit cloned on your computer, e.g.
  `git clone https://github.com/veerababu74/coding_agent_skills_plugins_agents.git ~/python-craft-kit`.

Each tool can install the kit in two ways:

- **From the marketplace:** one command, works in all your projects. Best for yourself.
- **Per project with `install.sh`:** copies the files into one project. Commit
  them and every teammate gets the same setup, with nothing to install.

### 5.1 Claude Code

**From the marketplace**

```text
/plugin marketplace add veerababu74/coding_agent_skills_plugins_agents
/plugin install python-craft@python-craft-kit
```

The same from a terminal: `claude plugin marketplace add veerababu74/coding_agent_skills_plugins_agents`, then
`claude plugin install python-craft@python-craft-kit`. Plugin skills get a
prefix: `/python-craft:python-fix`. Update with
`/plugin marketplace update python-craft-kit`.

**Per project**

```bash
~/python-craft-kit/install.sh /path/to/your-project --claude
cd /path/to/your-project
git add .claude CLAUDE.md AGENTS.md && git commit -m "Add Python Craft Kit"
```

This creates:

| Path | Contains |
|---|---|
| `CLAUDE.md` + `AGENTS.md` | the always-on rules |
| `.claude/skills/` | the 23 skills |
| `.claude/agents/` | the 13 agents |
| `.claude/hooks/` + `.claude/settings.json` | the hook scripts and the wiring that tells Claude Code when to run them |

Running it again upgrades in place. It appends to your existing
`CLAUDE.md`/`AGENTS.md` and merges hooks into your settings; it never
overwrites your own content.

**Check it works**

1. Start `claude` in your project.
2. Type `/plugin` (marketplace install): `python-craft` is listed and enabled.
3. Type `/hooks`: you should see `SessionStart`, `PreToolUse`, `PostToolUse` and `Stop` entries.
4. Type `/agents`: you should see `python-architect`, `data-architect` and the others.
5. Type `/` and look for `python-fix` and the other skills.
6. Ask: *"Which Python Craft skills apply to this project?"*

### 5.2 Cursor

**From a marketplace**

Cursor reviews plugins before listing them in its public marketplace. Until
`python-craft` is listed there:

- **Team marketplace** (Cursor Teams and Enterprise): an admin adds
  `https://github.com/veerababu74/coding_agent_skills_plugins_agents` as a team marketplace, and team members install
  `python-craft` from the marketplace panel.
- **Local plugin** (anyone):

  ```bash
  mkdir -p ~/.cursor/plugins/local
  cp -R ~/python-craft-kit/plugins/cursor ~/.cursor/plugins/local/python-craft
  ```

  Then run *Developer: Reload Window*.

Menu names change between Cursor versions; see
[Cursor's plugin docs](https://cursor.com/docs/plugins) if a step looks different.

**Per project**

```bash
~/python-craft-kit/install.sh /path/to/your-project --cursor
```

This creates:

| Path | Contains |
|---|---|
| `AGENTS.md` | the always-on rules (Cursor reads it automatically) |
| `.cursor/rules/*.mdc` | 16 focused rules; e.g. `python-data.mdc` applies to `**/*.py` |
| `.cursor/skills/` | the 23 skills |
| `.cursor/agents/` | the 13 agents |
| `.cursor/hooks/` + `.cursor/hooks.json` | 9 of the 11 hooks |

The session-start hint and the protected-files guard don't run in Cursor;
the rules cover what they would say.

**Use it:** open the chat in **Agent** mode and ask normally. To be explicit,
name the skill or agent: *"Use the python-fix skill on src/billing."*

**Check it works:** in *Cursor Settings*, look at **Rules** (you should see the
`.mdc` files), **Skills** and **Hooks**. Make a small edit through the agent and
look at the hook output in the Hooks log.

### 5.3 GitHub Copilot

**From the marketplace: Copilot CLI**

```bash
copilot plugin marketplace add veerababu74/coding_agent_skills_plugins_agents
copilot plugin install python-craft@python-craft-kit
copilot plugin list          # python-craft should be enabled
```

In a session, `/skills list` shows the skills and `/agent` the agents.
Update with `copilot plugin update python-craft`.

**From the marketplace: VS Code**

1. Command Palette → **Chat: Manage Plugin Marketplaces** → **Add Marketplace...**
2. Enter `veerababu74/coding_agent_skills_plugins_agents`.
3. Open **Customize** in the Chat panel, search for `python-craft`, select **Install**.

VS Code supports Copilot hooks only in part, so some automatic checks may not
run there.

**Per project (also for the Copilot cloud agent)**

```bash
~/python-craft-kit/install.sh /path/to/your-project --copilot
```

This creates:

| Path | Contains |
|---|---|
| `AGENTS.md` | the always-on rules (Copilot reads it automatically) |
| `.github/skills/` | the 23 skills |
| `.github/agents/*.agent.md` | the 13 agents, with Copilot tool names |
| `.github/hooks/python-craft/` + `.github/hooks/python-craft.json` | the 11 hooks |

The Copilot cloud agent (assigned an issue on GitHub.com) reads these files
from the repository, since it doesn't install plugins.

**Good to know**

- The hooks are `bash` commands. On Windows, use WSL.
- Copilot CLI also reads `.claude/settings.json`. If a repository has both the
  Claude Code and Copilot hooks, Copilot CLI runs both sets.

### 5.4 Turning Python Craft down or off: modes

| Mode | What runs |
|---|---|
| `off` | Only the safety guards (protected files, dangerous shell commands) |
| `lite` | Safety guards, session hints, and ruff, security and secret checks after each edit |
| `full` (default) | Everything, including "load a skill before the first Python edit" and the final quality gate |

In Claude Code type `/python-craft:mode lite` (or `off`, `full`, `status`).
Or install the panel, a bar above the prompt with Off / Lite / Full buttons
and a status line (mode, skill loaded, last check):
`/plugin install python-craft-panel@python-craft-kit`.
Add `--all-projects` to make it your default everywhere. Per-project installs
use `/python-craft-mode`. In Cursor and Copilot, create
`.claude/python-craft.json` containing `{"mode": "lite"}` in the project, or
set the environment variable `PYCRAFT_MODE=lite`.

### 5.5 Checking code that people write: pre-commit and GitHub Action

Hooks only run when an AI tool edits a file. A developer typing code by hand
never triggers them. To hold everyone to the same standard, run the same
checkers at two more moments:

- **Before each commit, on the developer's machine** (pre-commit). Add this
  to `.pre-commit-config.yaml` in your project, then run `pre-commit install`
  once:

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

  `git commit` now stops and lists the problems (file, line, code, fix).
  Fix them, `git add`, commit again.

- **On every pull request** (GitHub Action). Add
  `.github/workflows/python-craft.yml`:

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
            paths: src
  ```

  Findings show up as comments on the changed lines, and the check fails
  until they are fixed, so nothing slips into `main`.

A finding you disagree with can be silenced on its line with a reason, for
example `# frameworks: ignore[PCF505] internal service, timeout set on the session`,
or for the whole project in `[tool.pycraft.frameworks] disable = ["PCF505"]`
in `pyproject.toml`.

---

## Part 6: Everyday use, with example prompts

You don't need to learn commands. Ask in plain language; the descriptions
route your request to the right skill. Naming a skill or agent just makes it
certain.

| You type | What happens |
|---|---|
| *Add a refund endpoint to the orders API.* | `api-designer` designs it, `python-rest-api` guides the code, hooks check it, tests are required |
| *Add an invoices table with line items.* | `data-architect` designs it, `python-sqlalchemy` guides models and the Alembic migration |
| *Validate this webhook payload.* | `python-pydantic`: a strict input model at the edge |
| *Build the ticket router as a LangGraph workflow.* | `ai-architect`, then `python-langchain-langgraph` |
| *Move our agent to Google ADK with durable sessions.* | `python-google-adk` |
| *Write a prompt that sorts support emails into teams.* | `prompt-engineer`, `python-prompt-design`: prompt + eval cases |
| */python-fix src/legacy/* | quality report, then tests, fixes in priority order, before/after report |
| */python-scaffold billing-service* | a new project with layers, tooling, checks and CI |
| *Use the python-reviewer agent on this branch.* | an independent, read-only review |
| *Document the billing package with diagrams.* | `docs-writer`, `python-module-docs` |

**When a hook complains**, you'll see the AI fixing code right after an
edit. That's the system working. If a finding is a genuine exception, the AI
(or you) can silence that one line with a reason, e.g.
`# design: ignore[PCD201] the CLI needs this flag`. Use this rarely.

**To pause a check temporarily**, set an environment variable before starting
the tool, e.g. `PYCRAFT_STOP_CHECKS=ruff,pytest` (only those checks at stop) or
`PYCRAFT_STOP_CHECKS=off`.

---

## Part 7: Build your own

Every piece is a plain text file. You can add your team's own conventions
the same way this kit does.

### 7.1 Your own rule (instructions)

**When:** something must apply to every change.

**Claude Code, Codex, Copilot:** add a short section to `AGENTS.md`:

```markdown
## Our team rules
- Money is always `Decimal`, stored as `Numeric(12, 2)`.
- Every public function logs nothing personal: no emails, no names.
```

**Cursor, for rules that apply only to some files:** create
`.cursor/rules/billing.mdc`:

```markdown
---
description: Billing module conventions
globs: src/billing/**/*.py
alwaysApply: false
---

- Amounts are Decimal; round with ROUND_HALF_EVEN only in `billing/rounding.py`.
- Every invoice change emits an `InvoiceChanged` event.
```

**Keep rules short.** If a section grows past ~15 lines, move the detail into a skill.

### 7.2 Your own skill

**When:** detailed know-how needed only for some tasks, e.g. *"how we write
Celery tasks here"*.

**Step 1. Create the folder.** The folder name is the skill name: lowercase
letters, numbers and hyphens.

```
.claude/skills/company-celery/          # Claude Code (Copilot and Cursor read it too)
├── SKILL.md
└── references/
    └── retry-recipes.md
```

**Step 2. Write `SKILL.md`.**

````markdown
---
name: company-celery
description: How we write Celery tasks at ACME - idempotent tasks with explicit
  retries, task ids in logs, no ORM objects in arguments, and tests with
  task_always_eager. Use when creating, changing or reviewing Celery tasks or
  their schedules.
---

# Celery tasks at ACME

## Rules
1. Tasks are idempotent: running one twice must be safe, because Celery may
   deliver a message twice.
2. Pass ids, never ORM objects: arguments are serialised to JSON.
3. Retries are explicit: `autoretry_for=(TransientError,)`, `max_retries=5`,
   `retry_backoff=True`.

## Template
```python
@app.task(bind=True, autoretry_for=(TransientError,), max_retries=5, retry_backoff=True)
def send_invoice(self, invoice_id: str) -> None:
    """Email one invoice; safe to run twice (checks sent_at first)."""
    ...
```

## More
- Retry patterns for rate-limited APIs: `references/retry-recipes.md`.
````

**Step 3. Write a great description.** The AI decides to use your skill
*only* from it. Include:
- **what** it covers (topics, libraries, key words people would type);
- **when** to use it ("Use when creating, changing or reviewing...").

Weak: `description: Celery stuff.`
Strong: the example above.

**Step 4. Test it.** Start a new chat (skills load at startup) and ask
*"Add a Celery task that sends invoices."* Ask the AI which skill it used, or
call it directly: `/company-celery`. If it isn't picked up, improve the
description.

**Tips**
- Keep `SKILL.md` under ~500 lines; put long material in `references/`.
- Explain the *why* of each rule. The AI handles new cases better when it
  understands the reason.
- Show bad and good code side by side.

### 7.3 Your own agent

**When:** a recurring job that benefits from a separate, focused worker:
reviews, audits, migrations, research.

Create `.claude/agents/migration-reviewer.md` (Cursor also reads
`.claude/agents/`; for Copilot see the note below):

```markdown
---
name: migration-reviewer
description: Reviews Alembic migration scripts before merge - data loss, table
  locks on large tables, missing downgrade, non-reversible changes, and
  expand/contract for live columns. Use when a pull request adds or changes a
  file under migrations/versions/.
tools: Read, Grep, Glob, Bash
model: inherit
---

You are a database reliability engineer. You review migrations so that
deploying them never loses data or takes the site down.

## Method
1. List changed files under `migrations/versions/` (`git diff --name-only main`).
2. For each script check:
   - drops or renames a column still read by the code (grep for it);
   - adds a NOT NULL column without a default to an existing table;
   - creates an index without `postgresql_concurrently=True` on a big table;
   - has a working `downgrade()`.
3. Run `alembic upgrade head` and `alembic check` if a database is available.

## Report
For each finding: severity (BLOCKER / MAJOR / MINOR), file:line, the risk in
one sentence, and the exact fix. End with "safe to merge: yes/no".
```

**The parts:**
- `name` and `description`: when the main AI should hand work to this agent.
- `tools`: give the fewest tools needed. Reviewers get no `Edit`/`Write`.
- `model: inherit`: use the same model as the main chat.
- The body: the agent's role, method and report format. It starts with *no*
  memory of your chat, so the body must stand on its own.

**Use it:** *"Use the migration-reviewer agent on this branch."* In Claude
Code, `/agents` lists and creates agents interactively too.

**Copilot:** save the same content as `.github/agents/migration-reviewer.agent.md`
and replace the `tools:` line with Copilot's tool names (see its docs).

### 7.4 Your own hook

**When:** something must happen *every time*, without relying on the AI to
remember. Example: block `print()` in source files.

**Step 1. Write the script** `.claude/hooks/no_print.py`:

```python
#!/usr/bin/env python3
"""After an edit, refuse `print(` in source files (tests may print)."""

import json
import re
import sys
from pathlib import Path

PRINT_CALL = re.compile(r"^\s*print\(", re.MULTILINE)


def edited_file(event: dict) -> Path | None:
    """Claude Code sends tool_input.file_path; Cursor sends file_path."""
    raw = event.get("tool_input", {}).get("file_path") or event.get("file_path")
    return Path(raw) if raw else None


def main() -> None:
    """Exit 0 when clean; exit 2 with a message the AI will read otherwise."""
    event = json.load(sys.stdin)
    path = edited_file(event)
    if path is None or path.suffix != ".py" or "tests" in path.parts:
        sys.exit(0)
    if PRINT_CALL.search(path.read_text(encoding="utf-8")):
        print(
            f"{path}: uses print(). Use logging.getLogger(__name__) instead.",
            file=sys.stderr,
        )
        sys.exit(2)
    sys.exit(0)


if __name__ == "__main__":
    main()
```

**The whole contract is:** read JSON from stdin; exit `0` = fine; exit `2` +
a message on stderr = the AI sees the message and fixes it.

**Step 2. Test it by hand** before wiring it up:

```bash
echo '{"tool_input": {"file_path": "src/app/main.py"}}' | python3 .claude/hooks/no_print.py
echo "exit code: $?"
```

**Step 3. Wire it up.**

*Claude Code*: add to `.claude/settings.json` (merge with what's there):

```json
{
  "hooks": {
    "PostToolUse": [
      {
        "matcher": "Write|Edit|MultiEdit",
        "hooks": [
          { "type": "command", "command": "python3 .claude/hooks/no_print.py", "timeout": 15 }
        ]
      }
    ]
  }
}
```

- `PostToolUse`: run after a tool is used.
- `matcher`: only for these tools (file edits, not shell commands).
- `timeout`: seconds before the tool gives up on the script.

*Cursor*: add to `.cursor/hooks.json` under `afterFileEdit` (Cursor shows
the message in its hook log; this event can't block):

```json
{
  "version": 1,
  "hooks": {
    "afterFileEdit": [{ "command": "python3 .cursor/hooks/no_print.py", "timeout": 15 }]
  }
}
```

*Copilot*: hooks go in `.github/hooks/*.json` with Copilot's own event names
and format; follow its docs.

**Step 4. Check it:** in Claude Code run `/hooks`, then ask the AI to add a
`print` to a source file and watch it get corrected.

**Hook safety rules**
- Hooks run with **your** permissions, automatically. Only install hooks you have read.
- Keep them fast (a few seconds): they run after every edit.
- Never print secrets in messages.
- Fail open: if the hook itself breaks (missing tool, no network), exit `0`
  rather than blocking all work. This kit's hooks do that.

### 7.5 Your own plugin

**When:** you want to share your skills, agents and hooks across projects or
with other teams, with versions and one-command install.

**Step 1. Lay out the folders:**

```
acme-python-plugins/                    # a Git repository
├── .claude-plugin/
│   └── marketplace.json                # the list of plugins in this repository
└── plugins/
    └── acme-python/
        ├── .claude-plugin/
        │   └── plugin.json             # this plugin's manifest
        ├── skills/company-celery/SKILL.md
        ├── agents/migration-reviewer.md
        └── hooks/
            ├── hooks.json
            └── scripts/no_print.py
```

**Step 2. `plugins/acme-python/.claude-plugin/plugin.json`:**

```json
{
  "name": "acme-python",
  "version": "0.1.0",
  "description": "ACME's Celery skill, migration reviewer and no-print hook.",
  "author": { "name": "ACME platform team" }
}
```

**Step 3. `plugins/acme-python/hooks/hooks.json`.** Same format as
`settings.json`. `${CLAUDE_PLUGIN_ROOT}` is the plugin's installed folder:

```json
{
  "hooks": {
    "PostToolUse": [
      {
        "matcher": "Write|Edit|MultiEdit",
        "hooks": [
          {
            "type": "command",
            "command": "python3 \"${CLAUDE_PLUGIN_ROOT}/hooks/scripts/no_print.py\"",
            "timeout": 15
          }
        ]
      }
    ]
  }
}
```

**Step 4. `.claude-plugin/marketplace.json` at the repository root:**

```json
{
  "name": "acme-python-plugins",
  "owner": { "name": "ACME platform team" },
  "metadata": { "description": "ACME's shared Python skills, agents and hooks." },
  "plugins": [
    {
      "name": "acme-python",
      "source": "./plugins/acme-python",
      "description": "ACME's Celery skill, migration reviewer and no-print hook.",
      "version": "0.1.0"
    }
  ]
}
```

**Step 5. Validate, install and share:**

```bash
claude plugin validate .                      # checks the manifests
```

```text
/plugin marketplace add ./acme-python-plugins        # local test
/plugin install acme-python@acme-python-plugins
/plugin marketplace add acme/acme-python-plugins     # after pushing to GitHub
```

**Step 6. Release new versions:** raise `version` in both JSON files, push,
and users update from `/plugin`.

Look at this kit's `plugins/claude-code/` and `.claude-plugin/marketplace.json`
for a full working example.

**Step 7. Offer it in Cursor and GitHub Copilot too.** The same repository
can be a marketplace for every tool. Add one marketplace file per tool, each
pointing to a folder in that tool's format:

```
acme-python-plugins/
├── .claude-plugin/marketplace.json   # "source": "./plugins/claude-code"
├── .cursor-plugin/marketplace.json   # "source": "./plugins/cursor"
├── .github/plugin/marketplace.json   # "source": "./plugins/github-copilot"
└── plugins/
    ├── claude-code/      .claude-plugin/plugin.json, skills/, agents/, hooks/hooks.json
    ├── cursor/           .cursor-plugin/plugin.json, skills/, agents/, rules/, hooks/hooks.json
    └── github-copilot/   plugin.json, skills/, agents/*.agent.md, hooks/hooks.json
```

The marketplace files have the same shape (`name`, `owner`, `plugins` with
`name` and `source`). The differences are inside the plugin folders; see the
table in [2.6 Marketplaces](#26-marketplaces-where-plugins-are-shared).

- **Cursor manifest** `.cursor-plugin/plugin.json`:

  ```json
  {
    "name": "acme-python",
    "version": "0.1.0",
    "description": "ACME's Celery skill, migration reviewer and no-print hook.",
    "skills": "./skills/",
    "agents": "./agents/",
    "rules": "./rules/",
    "hooks": "./hooks/hooks.json"
  }
  ```

  Cursor hook file, with `${CURSOR_PLUGIN_ROOT}` for the plugin folder:

  ```json
  {
    "version": 1,
    "hooks": {
      "afterFileEdit": [
        { "command": "python3 \"${CURSOR_PLUGIN_ROOT}/hooks/scripts/no_print.py\"" }
      ]
    }
  }
  ```

- **Copilot manifest** `plugin.json` at the plugin's root:

  ```json
  {
    "name": "acme-python",
    "version": "0.1.0",
    "description": "ACME's Celery skill, migration reviewer and no-print hook.",
    "agents": "agents/",
    "skills": "skills/",
    "hooks": "hooks/hooks.json"
  }
  ```

  Copilot agents are `agents/NAME.agent.md` with Copilot tool names, e.g.
  `tools: ["view", "grep", "glob", "bash"]`. Copilot hook file:

  ```json
  {
    "version": 1,
    "hooks": {
      "PostToolUse": [
        {
          "type": "command",
          "matcher": "Edit|Write|edit|create",
          "bash": "python3 \"${PLUGIN_ROOT:-$HOME/.copilot/installed-plugins/acme-python-plugins/acme-python}/hooks/scripts/no_print.py\"",
          "timeoutSec": 15
        }
      ]
    }
  }
  ```

  The command uses `PLUGIN_ROOT` when Copilot provides it, and otherwise the
  folder where Copilot installs marketplace plugins
  (`installed-plugins/MARKETPLACE/PLUGIN`).

  In Copilot, a post-edit hook talks to the model by printing
  `{"additionalContext": "..."}` on stdout (exit code 2 only warns the user).
  This kit's hook library handles that for you with `--dialect copilot`.

Keep the skills in one place and generate the other folders with a small
script, as this kit does with `scripts/build_plugins.py`. Otherwise the
copies drift apart.

### 7.6 Which one should I build?

| You want... | Build a |
|---|---|
| A rule for every single change | rule in `AGENTS.md` / `.mdc` |
| Detailed know-how for some tasks | skill |
| A separate worker for a recurring job (review, audit, research) | agent |
| A check that must *always* run, or an action that must *never* happen | hook |
| To share any of the above with versions | plugin |

A good habit: when you correct the AI the same way twice, turn that
correction into a rule (if short and universal) or a skill (if detailed).
If it's checkable by a program, make it a hook too.

---

## Part 8: Troubleshooting

| Problem | Likely cause and fix |
|---|---|
| A skill is never used | Claude loads skills only when it decides they're needed. Make sure the mode is `full` (`/python-craft:mode status`): then the first Python edit is blocked until a skill is loaded. For your own skills, put the words you'd naturally type in the `description`, with a "Use when..." sentence. Or call it by name |
| Checks get in the way | Switch to `/python-craft:mode lite` (fewer checks) or `off` (only the safety guards), for one project or with `--all-projects` |
| Hooks don't run | Claude Code: check `/hooks`; make sure `python3 --version` is 3.11+. Codex asks you to approve new hooks (`/hooks`). Cursor: check *Settings → Hooks* and its log |
| A hook blocks something legitimate | Read its message: it names the safe alternative. Escape hatches: `PYCRAFT_ALLOW_PROTECTED=1`, `PYCRAFT_ALLOW_DANGEROUS=1`, `PYCRAFT_STOP_CHECKS=...` |
| The stop check never ends | It's reporting a real failing test or check. Read the reason, or run `make check` yourself to see it |
| `ruff`/`mypy`/`pytest` not found | Install them in the project (`uv add --dev ruff mypy pytest`). The hooks use the project's tools |
| The dependency check is silent | It needs network access to PyPI; offline it stays quiet on purpose |
| Sessions feel slow or expensive | Every skill and agent `description` is loaded into every session. Keep each one to one or two sentences; check with `claude plugin details python-craft@python-craft-kit` |
| An agent doesn't appear | Check the file is in `.claude/agents/` with valid frontmatter (`name`, `description`), then restart |

---

## Part 9: Glossary

- **AI agent / assistant**: the AI working in your tool, able to read files, edit them and run commands.
- **Context window**: the AI's working memory for one conversation. Everything loaded (rules, skills, files, chat) shares it.
- **Frontmatter**: the block between `---` lines at the top of a Markdown file, holding settings such as `name` and `description`.
- **Progressive disclosure**: loading a little first (descriptions) and more only when needed (full skill, then references).
- **Sub-agent**: an agent started by the main AI in its own separate conversation.
- **Event**: a moment the tool announces (session start, before a tool, after a tool, stop) and hooks attach to.
- **Exit code**: the number a program returns when it ends. `0` means success; this kit's hooks use `2` for "problem found".
- **Matcher**: the part of a hook's wiring that says which tools it applies to, e.g. `Write|Edit`.
- **Manifest**: a small JSON file describing a plugin or marketplace (`plugin.json`, `marketplace.json`).
- **Marketplace**: a catalog of plugins in a Git repository, added once to a tool; plugins are then installed by `PLUGIN@MARKETPLACE`.
- **Plugin id**: `python-craft@python-craft-kit` — the plugin name, then the marketplace name, both from the JSON files.
- **Composition root**: the single place (`bootstrap.py`) where an application wires its parts together.
- **Finding code**: the ID of a checker result, e.g. `PCF101`. The prefix tells you which checker produced it.

---

**Next steps:** install the kit in a small project, ask for one real change,
and watch the skills, agents and hooks at work. Then write one skill for a
rule your team repeats often. That's the fastest way to make the AI write
code the way *your* team does.

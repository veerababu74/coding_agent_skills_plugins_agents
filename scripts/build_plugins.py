#!/usr/bin/env python3
"""Build the Cursor and GitHub Copilot plugins from the Claude Code plugin.

``plugins/claude-code`` is the single source of skills, agents and hook scripts.
Each tool wants its own layout and file formats, so this script writes:

* ``plugins/cursor``: ``.cursor-plugin/plugin.json``, skills, agents, the
  ``cursor/rules`` files and ``hooks/hooks.json`` with ``${CURSOR_PLUGIN_ROOT}``.
* ``plugins/github-copilot``: ``plugin.json``, skills, ``agents/*.agent.md`` with
  Copilot tool names, and ``hooks/hooks.json`` in Copilot's ``version: 1`` format.
* One marketplace file per tool at the repository root:
  ``.claude-plugin/marketplace.json``, ``.cursor-plugin/marketplace.json`` and
  ``.github/plugin/marketplace.json``.

Usage:
    python scripts/build_plugins.py           # write everything
    python scripts/build_plugins.py --check   # exit 1 if the committed output is stale
"""

# A command-line tool: stdout is its output channel.
# ruff: noqa: T201

from __future__ import annotations

import filecmp
import json
import shutil
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

KIT = Path(__file__).resolve().parents[1]
SOURCE = KIT / "plugins" / "claude-code"
PANEL = KIT / "plugins" / "claude-code-panel"
CURSOR_RULES = KIT / "cursor" / "rules"
CURSOR_HOOKS = KIT / "cursor" / "hooks.json"

REPOSITORY = "https://github.com/veerababu74/coding_agent_skills_plugins_agents"
MARKETPLACE = "python-craft-kit"
PLUGIN = "python-craft"
OWNER = {"name": "python-craft-kit maintainers"}
MARKETPLACE_DESCRIPTION = (
    "Production-grade Python: SOLID, design patterns, clean architecture, "
    "SQLAlchemy, Pydantic, LangChain/LangGraph, Google ADK, secure and observable AI features."
)
IGNORED = shutil.ignore_patterns("__pycache__", "*.pyc", "tests")

# Claude Code tool names -> GitHub Copilot custom-agent tool names.
COPILOT_TOOLS = {
    "Read": "view",
    "Grep": "grep",
    "Glob": "glob",
    "Bash": "bash",
    "Edit": "edit",
    "Write": "create",
    "WebFetch": "web_fetch",
}
# Copilot matches PascalCase events against runtime and Claude tool names; list both.
COPILOT_EDIT_MATCHER = "Edit|Write|edit|create|str_replace_editor|apply_patch"
COPILOT_SHELL_MATCHER = "Bash|bash"
# Hook commands find the scripts in the installed plugin; Copilot's documented install
# path is the fallback when the runtime gives no plugin-root variable to hook commands.
COPILOT_ROOT = (
    f'"${{PLUGIN_ROOT:-${{COPILOT_HOME:-$HOME/.copilot}}/installed-plugins/{MARKETPLACE}/{PLUGIN}}}'
)


@dataclass(frozen=True)
class Manifest:
    """What every generated manifest repeats from the Claude Code plugin."""

    version: str
    keywords: list[str]


def read_manifest() -> Manifest:
    """Version and keywords of the source plugin (the one place they are set)."""
    data = json.loads((SOURCE / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    return Manifest(version=str(data["version"]), keywords=list(data["keywords"]))


def write_json(path: Path, data: object) -> None:
    """Write pretty JSON with a trailing newline, creating parent folders."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def count(folder: Path, pattern: str) -> int:
    """How many files or folders in ``folder`` match ``pattern``."""
    return len(list(folder.glob(pattern)))


def count_hooks(hooks: dict[str, object]) -> int:
    """Number of hook commands in a ``{"hooks": {event: [entries]}}`` file."""
    events = hooks["hooks"]
    assert isinstance(events, dict)  # noqa: S101 - our own generated structure
    return sum(len(entries) for entries in events.values())


def split_frontmatter(text: str) -> tuple[dict[str, str], str]:
    """Split a Markdown file into its ``key: value`` frontmatter and its body."""
    _, header, body = text.split("---\n", 2)
    fields: dict[str, str] = {}
    for line in header.splitlines():
        key, _, value = line.partition(":")
        fields[key.strip()] = value.strip()
    return fields, body


# ------------------------------------------------------------------ Cursor


def cursor_hooks() -> dict[str, object]:
    """``cursor/hooks.json`` with script paths inside the installed plugin."""
    text = CURSOR_HOOKS.read_text(encoding="utf-8")
    text = text.replace(
        "python3 .cursor/hooks/", 'python3 \\"${CURSOR_PLUGIN_ROOT}/hooks/scripts/'
    ).replace('.py --dialect cursor"', '.py\\" --dialect cursor"')
    hooks: dict[str, object] = json.loads(text)
    return hooks


def build_cursor(out: Path, manifest: Manifest) -> None:
    """Write the Cursor plugin into ``out``."""
    shutil.copytree(SOURCE / "skills", out / "skills", ignore=IGNORED)
    shutil.copytree(SOURCE / "agents", out / "agents", ignore=IGNORED)
    shutil.copytree(CURSOR_RULES, out / "rules", ignore=IGNORED)
    shutil.copytree(SOURCE / "hooks" / "scripts", out / "hooks" / "scripts", ignore=IGNORED)
    hooks = cursor_hooks()
    write_json(out / "hooks" / "hooks.json", hooks)
    skills, agents, rules = (
        count(out / "skills", "*/SKILL.md"),
        count(out / "agents", "*.md"),
        count(out / "rules", "*.mdc"),
    )
    hook_count = count_hooks(hooks)
    write_json(
        out / ".cursor-plugin" / "plugin.json",
        {
            "name": PLUGIN,
            "displayName": "Python Craft",
            "version": manifest.version,
            "description": (
                "Production-grade Python for Cursor: SOLID, design patterns, REST APIs, "
                "SQLAlchemy, Pydantic, LangChain/LangGraph, Google ADK, testing, security "
                f"and AI features. {skills} skills, {agents} agents, {rules} rules and "
                f"{hook_count} hooks that check every edit."
            ),
            "author": OWNER,
            "homepage": REPOSITORY,
            "repository": REPOSITORY,
            "license": "MIT",
            "keywords": manifest.keywords,
            "category": "developer-tools",
            "skills": "./skills/",
            "agents": "./agents/",
            "rules": "./rules/",
            "hooks": "./hooks/hooks.json",
        },
    )
    (out / "README.md").write_text(
        PLUGIN_README.format(
            tool="Cursor",
            contents=f"{skills} skills, {agents} agents, {rules} rules, {hook_count} hooks",
            generated="`plugins/claude-code` and `cursor/` by `scripts/build_plugins.py`",
        ),
        encoding="utf-8",
    )


# ------------------------------------------------------------------ GitHub Copilot


def copilot_agent(source: Path) -> str:
    """A Claude Code agent file rewritten as a Copilot ``.agent.md`` file."""
    fields, body = split_frontmatter(source.read_text(encoding="utf-8"))
    tools = [COPILOT_TOOLS[name.strip()] for name in fields["tools"].split(",")]
    header = (
        f"name: {fields['name']}\n"
        f"description: {fields['description']}\n"
        f"tools: {json.dumps(tools)}\n"
    )
    return f"---\n{header}---\n{body}"


def copilot_command(script: str, timeout: int, matcher: str | None = None) -> dict[str, object]:
    """One Copilot command hook running a kit script in the copilot dialect."""
    entry: dict[str, object] = {"type": "command"}
    if matcher:
        entry["matcher"] = matcher
    entry["bash"] = f'python3 {COPILOT_ROOT}/hooks/scripts/{script}.py" --dialect copilot'
    entry["timeoutSec"] = timeout
    return entry


def copilot_hooks() -> dict[str, object]:
    """The kit's hooks in Copilot's format (PascalCase, VS Code compatible events)."""
    post_edit = [
        ("python_quality_gate", 60),
        ("design_gate", 30),
        ("security_gate", 30),
        ("ai_gate", 30),
        ("framework_gate", 30),
        ("dependency_gate", 60),
        ("secret_scan", 15),
    ]
    return {
        "version": 1,
        "hooks": {
            "SessionStart": [copilot_command("session_context", 15)],
            "PreToolUse": [
                copilot_command("protect_files", 15, COPILOT_EDIT_MATCHER),
                copilot_command("guard_bash", 10, COPILOT_SHELL_MATCHER),
            ],
            "PostToolUse": [
                copilot_command(script, timeout, COPILOT_EDIT_MATCHER)
                for script, timeout in post_edit
            ],
            "Stop": [copilot_command("stop_quality_gate", 900)],
        },
    }


def build_copilot(out: Path, manifest: Manifest) -> None:
    """Write the GitHub Copilot plugin into ``out``."""
    shutil.copytree(SOURCE / "skills", out / "skills", ignore=IGNORED)
    shutil.copytree(SOURCE / "hooks" / "scripts", out / "hooks" / "scripts", ignore=IGNORED)
    (out / "agents").mkdir(parents=True)
    for agent in sorted((SOURCE / "agents").glob("*.md")):
        (out / "agents" / f"{agent.stem}.agent.md").write_text(
            copilot_agent(agent), encoding="utf-8"
        )
    hooks = copilot_hooks()
    write_json(out / "hooks" / "hooks.json", hooks)
    skills, agents = count(out / "skills", "*/SKILL.md"), count(out / "agents", "*.agent.md")
    hook_count = count_hooks(hooks)
    write_json(
        out / "plugin.json",
        {
            "name": PLUGIN,
            "description": (
                "Production-grade Python for GitHub Copilot: SOLID, design patterns, REST APIs, "
                "SQLAlchemy, Pydantic, LangChain/LangGraph, Google ADK, testing, security and "
                f"AI features. {skills} skills, {agents} agents and {hook_count} hooks that "
                "check every edit."
            ),
            "version": manifest.version,
            "author": OWNER,
            "homepage": REPOSITORY,
            "repository": REPOSITORY,
            "license": "MIT",
            "keywords": manifest.keywords,
            "category": "development",
            "agents": "agents/",
            "skills": "skills/",
            "hooks": "hooks/hooks.json",
        },
    )
    (out / "README.md").write_text(
        PLUGIN_README.format(
            tool="GitHub Copilot",
            contents=f"{skills} skills, {agents} agents, {hook_count} hooks",
            generated="`plugins/claude-code` by `scripts/build_plugins.py`",
        ),
        encoding="utf-8",
    )


PLUGIN_README = """\
# Python Craft for {tool}

Generated from {generated}. Do not edit the files here: change the source
and run `make plugins`.

Contents: {contents}.

Install instructions: see the repository README, section "Install from a marketplace".
"""


# ------------------------------------------------------------------ marketplaces


def marketplace(source: str, description: str, manifest: Manifest) -> dict[str, object]:
    """One marketplace catalog listing the plugin at ``source``."""
    return {
        "name": MARKETPLACE,
        "owner": OWNER,
        "metadata": {"description": MARKETPLACE_DESCRIPTION, "version": manifest.version},
        "plugins": [
            {
                "name": PLUGIN,
                "source": source,
                "description": description,
                "version": manifest.version,
            }
        ],
    }


def build_marketplaces(root: Path, manifest: Manifest) -> None:
    """Write one marketplace file per tool under ``root``."""
    claude = json.loads((SOURCE / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    claude_catalog = marketplace("./plugins/claude-code", claude["description"], manifest)
    claude_catalog["plugins"][0] |= {  # type: ignore[index]
        "category": "development",
        "keywords": manifest.keywords,
    }
    panel = json.loads((PANEL / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    claude_catalog["plugins"].append(  # type: ignore[attr-defined]
        {
            "name": panel["name"],
            "source": "./plugins/claude-code-panel",
            "description": f"{panel['description']}. Needs the python-craft plugin.",
            "version": panel["version"],
            "category": "development",
            "keywords": ["python", "python-craft", "panel", "ui", "modes"],
        }
    )
    write_json(root / ".claude-plugin" / "marketplace.json", claude_catalog)
    write_json(
        root / ".cursor-plugin" / "marketplace.json",
        marketplace(
            "./plugins/cursor",
            "Production-grade Python skills, agents, rules and hooks for Cursor.",
            manifest,
        ),
    )
    write_json(
        root / ".github" / "plugin" / "marketplace.json",
        marketplace(
            "./plugins/github-copilot",
            "Production-grade Python skills, agents and hooks for GitHub Copilot.",
            manifest,
        ),
    )


# ------------------------------------------------------------------ build and check

OUTPUTS = (
    "plugins/cursor",
    "plugins/github-copilot",
    ".claude-plugin/marketplace.json",
    ".cursor-plugin/marketplace.json",
    ".github/plugin/marketplace.json",
)


def build(root: Path) -> None:
    """Write every generated file under ``root`` (the kit, or a scratch folder)."""
    manifest = read_manifest()
    for folder, builder in (("cursor", build_cursor), ("github-copilot", build_copilot)):
        target = root / "plugins" / folder
        shutil.rmtree(target, ignore_errors=True)
        builder(target, manifest)
    build_marketplaces(root, manifest)


def differences(expected: Path, actual: Path) -> list[str]:
    """Relative paths that differ between two generated trees."""
    stale: list[str] = []
    for output in OUTPUTS:
        left, right = expected / output, actual / output
        if left.is_file() or right.is_file():
            if not (right.is_file() and filecmp.cmp(left, right, shallow=False)):
                stale.append(output)
            continue
        stale += _tree_differences(left, right, output)
    return stale


def _tree_differences(left: Path, right: Path, prefix: str) -> list[str]:
    if not right.is_dir():
        return [prefix]
    files = {p.relative_to(left) for p in left.rglob("*") if p.is_file()}
    files |= {
        p.relative_to(right)
        for p in right.rglob("*")
        if p.is_file() and "__pycache__" not in p.parts
    }
    return [
        f"{prefix}/{name}"
        for name in sorted(files)
        if not (
            (left / name).is_file()
            and (right / name).is_file()
            and filecmp.cmp(left / name, right / name, shallow=False)
        )
    ]


def main(argv: list[str]) -> int:
    """Build the plugins, or with ``--check`` report whether they are up to date."""
    if "--check" not in argv:
        build(KIT)
        print("built " + ", ".join(OUTPUTS))
        return 0
    with tempfile.TemporaryDirectory() as scratch:
        build(Path(scratch))
        stale = differences(Path(scratch), KIT)
    if stale:
        print("Generated plugin files are out of date (run `make plugins`):")
        print("\n".join(f"  {path}" for path in stale))
        return 1
    print("Cursor and GitHub Copilot plugins are up to date.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

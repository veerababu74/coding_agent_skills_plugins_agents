#!/usr/bin/env python3
"""Stop hook: before the agent declares "done", run the project's quality gates.

If Python files changed (per ``git status``) and ruff, mypy or pytest fails,
the agent is asked to keep working and fix the failures. It runs at most once
per stop attempt (``stop_hook_active`` prevents loops) and skips tools that
aren't installed.

Configure with ``PYCRAFT_STOP_CHECKS`` (comma-separated, default
``ruff,mypy,pytest``; set to ``off`` to disable).

Events: Claude Code/Codex ``Stop``, Cursor ``stop``.
"""

import os
from pathlib import Path

from _hooklib import allow, keep_working, read_event, run, tail, tool_command

DEFAULT_CHECKS = "ruff,mypy,pytest"
CHECK_ARGS: dict[str, list[str]] = {
    "ruff": ["check", "."],
    "mypy": [],  # files come from [tool.mypy] in pyproject.toml
    "pytest": ["-q", "-x", "--no-header", "-p", "no:cacheprovider"],
}
CHECK_TIMEOUT_SECONDS = 300


def python_files_changed(project_dir: Path) -> bool:
    """True if git reports modified/added Python files (or git is unavailable)."""
    result = run(["git", "status", "--porcelain"], project_dir, timeout=15)
    if result.returncode != 0 or result.stderr.startswith("skipped"):
        return True  # not a git repo: be conservative and check
    return any(line.rstrip().endswith((".py", ".pyi")) for line in result.stdout.splitlines())


def main() -> None:
    """Run configured checks and ask the agent to fix failures."""
    event = read_event()
    checks = os.environ.get("PYCRAFT_STOP_CHECKS", DEFAULT_CHECKS)
    project = event.cwd
    if (
        event.stop_hook_active
        or checks.strip().lower() == "off"
        or not (project / "pyproject.toml").is_file()
        or not python_files_changed(project)
    ):
        allow()

    failures: list[str] = []
    for check in (c.strip() for c in checks.split(",") if c.strip() in CHECK_ARGS):
        command = tool_command(project, check)
        if command is None:
            continue
        result = run([*command, *CHECK_ARGS[check]], project, timeout=CHECK_TIMEOUT_SECONDS)
        if result.returncode != 0:
            failures.append(f"## {check} failed\n{tail(result.stdout + result.stderr, 30)}")
    if failures:
        keep_working(
            event,
            "Quality gates failed. Fix these before finishing:\n\n" + "\n\n".join(failures),
        )
    allow()


if __name__ == "__main__":
    main()

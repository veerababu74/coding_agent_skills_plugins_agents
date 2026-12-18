#!/usr/bin/env python3
"""Stop hook: before the agent declares "done", run the project's quality gates.

If Python files changed (per ``git status``) and ruff, mypy, pytest or the
design check (on the changed files only) fails, the agent is asked to keep
working and fix the failures. It runs at most once
per stop attempt (``stop_hook_active`` prevents loops) and skips tools that
aren't installed.

Configure with ``PYCRAFT_STOP_CHECKS`` (comma-separated, default
``ruff,mypy,pytest,design``; set to ``off`` to disable).

Events: Claude Code/Codex ``Stop``, Cursor ``stop``.
"""

import os
from pathlib import Path

from _hooklib import allow, keep_working, read_event, run, tail, tool_command
from design_check import check_paths, load_config

DEFAULT_CHECKS = "ruff,mypy,pytest,design"
TEST_DIRS = frozenset({"tests", "test"})
CHECK_ARGS: dict[str, list[str]] = {
    "ruff": ["check", "."],
    "mypy": [],  # files come from [tool.mypy] in pyproject.toml
    "pytest": ["-q", "-x", "--no-header", "-p", "no:cacheprovider"],
}
CHECK_TIMEOUT_SECONDS = 300


def changed_python_files(project_dir: Path) -> list[Path] | None:
    """Modified/added Python files per git; ``None`` when git is unavailable."""
    result = run(["git", "status", "--porcelain", "-uall"], project_dir, timeout=15)
    if result.returncode != 0 or result.stderr.startswith("skipped"):
        return None
    paths = [line[3:].split(" -> ")[-1].strip('"') for line in result.stdout.splitlines()]
    return [
        project_dir / path
        for path in paths
        if path.endswith((".py", ".pyi")) and (project_dir / path).is_file()
    ]


def design_failures(project_dir: Path, changed: list[Path] | None) -> str | None:
    """Design findings for changed, non-test files (all source files without git)."""
    targets = changed if changed is not None else [project_dir]
    targets = [t for t in targets if not TEST_DIRS & set(t.relative_to(project_dir).parts)]
    findings = check_paths(targets, load_config(project_dir)) if targets else []
    return "\n".join(f.as_text() for f in findings) or None


def main() -> None:
    """Run configured checks and ask the agent to fix failures."""
    event = read_event()
    checks = os.environ.get("PYCRAFT_STOP_CHECKS", DEFAULT_CHECKS)
    project = event.cwd
    if (
        event.stop_hook_active
        or checks.strip().lower() == "off"
        or not (project / "pyproject.toml").is_file()
    ):
        allow()
    changed = changed_python_files(project)
    if changed == []:
        allow()

    failures: list[str] = []
    requested = {c.strip() for c in checks.split(",")}
    if "design" in requested and (design := design_failures(project, changed)):
        failures.append(f"## design check failed (SOLID / patterns)\n{tail(design, 30)}")
    for check in (c for c in CHECK_ARGS if c in requested):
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

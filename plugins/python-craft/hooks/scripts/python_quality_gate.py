#!/usr/bin/env python3
"""PostToolUse hook: format and lint the Python file Claude just edited.

Reads the hook event (JSON) from stdin. If the edited file is a ``.py`` file
and ruff is available, runs ``ruff format`` and ``ruff check --fix`` on it.
Remaining lint violations are written to stderr with exit code 2, which
Claude Code shows to Claude so it fixes them. Never blocks when ruff is
missing or the event is not about a Python file.
"""

# Runs only the trusted local ruff binary on a file path, never through a shell.
# ruff: noqa: S603, RUF100

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

FEEDBACK_EXIT_CODE = 2
MAX_FEEDBACK_CHARS = 4000


def edited_python_file(event: dict[str, object]) -> Path | None:
    """Return the edited path if it is an existing Python file."""
    tool_input = event.get("tool_input")
    if not isinstance(tool_input, dict):
        return None
    raw_path = tool_input.get("file_path")
    if not isinstance(raw_path, str) or not raw_path.endswith((".py", ".pyi")):
        return None
    path = Path(raw_path)
    return path if path.is_file() else None


def ruff_command(project_dir: Path) -> list[str] | None:
    """Prefer the project's own ruff (via uv), fall back to a global one."""
    if (project_dir / "uv.lock").is_file() and shutil.which("uv"):
        return ["uv", "run", "--quiet", "ruff"]
    if ruff := shutil.which("ruff"):
        return [ruff]
    return None


def run(cmd: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    """Run a command, capturing output, never raising on failure."""
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, check=False)


def main() -> int:
    """Entry point for the hook."""
    try:
        event = json.load(sys.stdin)
    except json.JSONDecodeError:
        return 0
    path = edited_python_file(event)
    if path is None:
        return 0
    project_dir = Path(str(event.get("cwd") or path.parent))
    ruff = ruff_command(project_dir)
    if ruff is None:
        return 0

    run([*ruff, "format", str(path)], project_dir)
    result = run([*ruff, "check", "--fix", "--output-format=concise", str(path)], project_dir)
    if result.returncode == 0:
        return 0

    feedback = (result.stdout + result.stderr).strip()[:MAX_FEEDBACK_CHARS]
    sys.stderr.write(f"ruff found issues in {path} - please fix them:\n{feedback}\n")
    return FEEDBACK_EXIT_CODE


if __name__ == "__main__":
    sys.exit(main())

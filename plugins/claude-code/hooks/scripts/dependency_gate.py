#!/usr/bin/env python3
"""Post-edit hook: when dependencies change, check them against PyPI.

After an edit to ``pyproject.toml`` or ``requirements*.txt``, reports
dependencies with no lower bound, floors behind the latest release, and
locked/minimum versions with published vulnerabilities, so the agent uses
current, safe versions instead of ones remembered from training data.
Offline or for unknown packages it stays silent.

Events: Claude Code/Codex ``PostToolUse`` (Write|Edit|MultiEdit|apply_patch),
Cursor ``afterFileEdit``.
"""

from pathlib import Path

from _hooklib import allow, feedback, read_event
from dependency_check import check_files, default_index


def is_dependency_file(path: Path) -> bool:
    """pyproject.toml or a pip requirements file."""
    return path.name == "pyproject.toml" or (
        path.name.startswith("requirements") and path.suffix == ".txt"
    )


def main() -> None:
    """Report outdated or vulnerable dependencies in edited dependency files."""
    event = read_event()
    targets = [p for p in event.file_paths if is_dependency_file(p) and p.is_file()]
    if not targets:
        allow()
    findings = check_files(targets, default_index())
    if not findings:
        allow()
    feedback(
        event,
        "Dependency check (live PyPI data) found problems. Use current releases: run "
        "`uv add <pkg>` / `uv lock --upgrade-package <pkg>`, read the changelog for major "
        "upgrades, and re-run the tests. Keep an older floor only with "
        "`# deps: ignore[CODE] <reason>` on its line:\n" + "\n".join(f.as_text() for f in findings),
    )


if __name__ == "__main__":
    main()

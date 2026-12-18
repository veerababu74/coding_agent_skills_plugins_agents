#!/usr/bin/env python3
"""Post-edit hook: design-check each Python class and function the agent just wrote.

Runs ``design_check`` (SOLID, design-pattern and naming rules) on the edited
files and sends findings back to the agent with the refactoring that fixes
each. Test files are skipped.

Events: Claude Code/Codex ``PostToolUse`` (Write|Edit|MultiEdit|apply_patch),
Cursor ``afterFileEdit``.
"""

from _hooklib import allow, feedback, read_event
from design_check import check_source, load_config

TEST_DIRS = frozenset({"tests", "test"})


def main() -> None:
    """Report design findings for edited, non-test Python files."""
    event = read_event()
    report: list[str] = []
    for path in event.python_files:
        if not path.is_file() or TEST_DIRS & set(path.parts) or path.name.startswith("test_"):
            continue
        config = load_config(path)
        source = path.read_text(encoding="utf-8", errors="ignore")
        report += [finding.as_text() for finding in check_source(source, path, config)]
    if not report:
        allow()
    feedback(
        event,
        "Design check found problems in code you just wrote. Fix them now (each line names the "
        "refactoring); if one is a deliberate exception, add `# design: ignore[CODE] <reason>`:\n"
        + "\n".join(report),
    )


if __name__ == "__main__":
    main()

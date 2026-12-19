#!/usr/bin/env python3
"""Post-edit hook: check each Python file the agent just wrote for outdated framework use.

Runs ``framework_check`` (SQLAlchemy 1.x style, Pydantic v1 APIs, removed
LangChain 0.x APIs, LangGraph and ADK misuse) and sends findings back with the
fix. Test files and migrations are skipped.

Events: Claude Code/Codex ``PostToolUse`` (Write|Edit|MultiEdit|apply_patch),
Cursor ``afterFileEdit``.
"""

from _hooklib import allow, feedback, read_event
from framework_check import check_source, load_framework_config

SKIPPED_DIRS = frozenset({"tests", "test", "migrations"})


def main() -> None:
    """Report framework findings for edited, non-test Python files."""
    event = read_event()
    report: list[str] = []
    for path in event.python_files:
        if not path.is_file() or SKIPPED_DIRS & set(path.parts) or path.name.startswith("test_"):
            continue
        source = path.read_text(encoding="utf-8", errors="ignore")
        report += [f.as_text() for f in check_source(source, path, load_framework_config(path))]
    if not report:
        allow()
    feedback(
        event,
        "Framework check found outdated or fragile SQLAlchemy/Pydantic/LangChain/LangGraph/ADK "
        "code you just wrote. Fix it now (each line names the fix; the python-sqlalchemy, "
        "python-pydantic, python-langchain-langgraph and python-google-adk skills explain why). "
        "Only for a verified false positive, add `# frameworks: ignore[CODE] <reason>`:\n"
        + "\n".join(report),
    )


if __name__ == "__main__":
    main()

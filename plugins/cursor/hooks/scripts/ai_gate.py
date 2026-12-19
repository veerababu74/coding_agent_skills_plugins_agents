#!/usr/bin/env python3
"""Post-edit hook: check each Python file the agent just wrote for LLM-code mistakes.

Runs ``ai_check`` (missing timeouts, hard-coded model ids, unbounded agent loops,
``json.loads`` on model text, ``content[0].text``, user input in the system
prompt, hand-written retry loops) and sends findings back with the fix. Test
files are skipped.

Events: Claude Code/Codex ``PostToolUse`` (Write|Edit|MultiEdit|apply_patch),
Cursor ``afterFileEdit``.
"""

from _hooklib import allow, feedback, read_event
from ai_check import check_source, load_ai_config

TEST_DIRS = frozenset({"tests", "test"})


def main() -> None:
    """Report AI findings for edited, non-test Python files."""
    event = read_event()
    report: list[str] = []
    for path in event.python_files:
        if not path.is_file() or TEST_DIRS & set(path.parts) or path.name.startswith("test_"):
            continue
        source = path.read_text(encoding="utf-8", errors="ignore")
        report += [f.as_text() for f in check_source(source, path, load_ai_config(path))]
    if not report:
        allow()
    feedback(
        event,
        "AI check found LLM-code problems in code you just wrote. Fix them now (each line names "
        "the fix; the python-llm-apps skill explains why). Only for a verified false positive, "
        "add `# ai: ignore[CODE] <reason>`:\n" + "\n".join(report),
    )


if __name__ == "__main__":
    main()

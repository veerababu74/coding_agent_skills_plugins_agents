#!/usr/bin/env python3
"""Post-edit hook: security-check each Python file the agent just wrote.

Runs ``security_check`` (CORS, JWT, SQL injection, password hashing, secrets in
logs, CSRF, XSS, mass assignment...) on the edited files and sends findings back
with the fix. ruff's bandit rules run in ``python_quality_gate``. Test files are
skipped.

Events: Claude Code/Codex ``PostToolUse`` (Write|Edit|MultiEdit|apply_patch),
Cursor ``afterFileEdit``.
"""

from _hooklib import allow, feedback, read_event
from security_check import check_source, load_security_config

TEST_DIRS = frozenset({"tests", "test"})


def main() -> None:
    """Report security findings for edited, non-test Python files."""
    event = read_event()
    report: list[str] = []
    for path in event.python_files:
        if not path.is_file() or TEST_DIRS & set(path.parts) or path.name.startswith("test_"):
            continue
        source = path.read_text(encoding="utf-8", errors="ignore")
        findings = check_source(source, path, load_security_config(path))
        report += [finding.as_text() for finding in findings]
    if not report:
        allow()
    feedback(
        event,
        "Security check found vulnerabilities in code you just wrote. Fix them now (each line "
        "names the fix; the python-security skill explains why). Only for a verified false "
        "positive, add `# security: ignore[CODE] <reason>`:\n" + "\n".join(report),
    )


if __name__ == "__main__":
    main()

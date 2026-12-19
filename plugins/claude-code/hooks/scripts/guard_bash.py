#!/usr/bin/env python3
"""Pre-shell hook: block destructive or quality-gate-bypassing shell commands.

The agent is told why, so it can choose a safe alternative or ask the user.
Set ``PYCRAFT_ALLOW_DANGEROUS=1`` to bypass deliberately.

Events: Claude Code ``PreToolUse`` (Bash), Codex ``PreToolUse`` (shell),
Cursor ``beforeShellExecution``.
"""

import os
import re

from _hooklib import allow, deny, read_event

# (pattern, why it's blocked / what to do instead). Patterns are case-insensitive.
RULES: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(pattern, re.IGNORECASE), reason)
    for pattern, reason in (
        (r"\brm\s+(-[a-z]*\s+)*-[a-z]*[rf][a-z]*\s+(-[a-z]*\s+)*(/|~|\$home|\*|\.\.?/?)(\s|$)",
         "recursive delete of a root, home, parent or wildcard path"),
        (r"\bgit\s+push\b(?=.*\s(--force(?!-with-lease)|-f)\b)",
         "force push rewrites shared history; use --force-with-lease on your own branch, or ask"),
        (r"\bgit\s+reset\s+--hard\b", "discards uncommitted work; ask the user first"),
        (r"\bgit\s+clean\s+-[a-z]*f", "deletes untracked files permanently; ask the user first"),
        (r"\bgit\s+(commit|push)\b.*\s--no-verify\b",
         "skips the pre-commit quality gates; fix the failing checks instead"),
        (r"\b(curl|wget)\b[^|]*\|\s*(sudo\s+)?(ba|z)?sh\b",
         "piping a download into a shell runs unreviewed code"),
        (r"\bchmod\s+(-[a-z]+\s+)*0?777\b", "world-writable permissions are a security risk"),
        (r"\b(drop\s+(database|schema|table)|truncate\s+table)\b",
         "destructive database statement; use a reviewed migration or ask the user"),
        (r"\b(mkfs|dd\s+if=)", "low-level disk command"),
        (r":\(\)\s*\{\s*:\|:&\s*\};:", "fork bomb"),
    )
)  # fmt: skip


def blocked_reason(command: str) -> str | None:
    """Return why ``command`` is blocked, or ``None`` if it may run."""
    for pattern, reason in RULES:
        if pattern.search(command):
            return reason
    return None


def main() -> None:
    """Deny dangerous commands; allow everything else."""
    event = read_event()
    if not event.command or os.environ.get("PYCRAFT_ALLOW_DANGEROUS") == "1":
        allow()
    if reason := blocked_reason(event.command):
        deny(event, f"Blocked command `{event.command}`: {reason}.")
    allow()


if __name__ == "__main__":
    main()

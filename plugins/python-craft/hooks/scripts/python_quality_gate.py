#!/usr/bin/env python3
"""Post-edit hook: auto-format and lint each Python file the agent just edited.

Runs ``ruff check --fix`` then ``ruff format`` on the edited files. Anything
ruff cannot fix is sent back to the agent to fix. Silently does nothing when
ruff isn't installed or no Python file was edited.

Events: Claude Code/Codex ``PostToolUse`` (Write|Edit|MultiEdit|apply_patch),
Cursor ``afterFileEdit``.
"""

from _hooklib import allow, feedback, read_event, run, tail, tool_command


def main() -> None:
    """Format, auto-fix, and report remaining lint issues."""
    event = read_event()
    files = [str(path) for path in event.python_files if path.is_file()]
    if not files:
        allow()
    ruff = tool_command(event.cwd, "ruff")
    if ruff is None:
        allow()

    # Fix first (e.g. drop unused imports), then format the result, then report leftovers.
    run([*ruff, "check", "--fix", "--quiet", *files], event.cwd)
    run([*ruff, "format", "--quiet", *files], event.cwd)
    result = run([*ruff, "check", "--output-format=concise", *files], event.cwd)
    if result.returncode == 0:
        allow()
    feedback(event, f"ruff found issues you must fix:\n{tail(result.stdout + result.stderr)}")


if __name__ == "__main__":
    main()

"""Shared plumbing for the kit's hooks: one event model for Claude Code, Codex and Cursor.

Each hook script reads the event with ``read_event()``, applies its single rule,
and answers through ``allow()``, ``deny()``, ``feedback()`` or ``keep_working()``.
Output conventions differ per tool, so they live here and nowhere else:

* Claude Code and Codex (``--dialect claude``, the default): block or give
  feedback by writing to stderr and exiting with code 2; Stop hooks answer with
  ``{"decision": "block", "reason": ...}`` on stdout.
* Cursor (``--dialect cursor``): JSON on stdout, ``{"permission": "deny", ...}``
  for pre-action hooks and ``{"followup_message": ...}`` for stop hooks.
  Verify these against Cursor's current hooks documentation.
* GitHub Copilot (``--dialect copilot``): the kit wires its PascalCase events
  (``PreToolUse``, ``PostToolUse``, ``Stop``, ``SessionStart``), whose payloads use
  Claude-style ``tool_name``/``tool_input``. Answers are JSON on stdout:
  ``{"permissionDecision": "deny", "permissionDecisionReason": ...}`` before a tool,
  ``{"additionalContext": ...}`` after a tool or at session start, and
  ``{"decision": "block", "reason": ...}`` at stop. Copilot's ``view`` tool also
  carries a ``path``, so only edit tools count as edits.

Hooks must never break the agent: on unexpected input they allow the action.

Modes (``off`` / ``lite`` / ``full``) decide which hooks run; see ``craft_mode``.
``read_event`` applies them, so a hook that is switched off exits quietly before
doing any work. The safety guards (protected files, dangerous commands) run in
every mode.
"""

# This module runs only from the agents' hook runners, which read stdout/stderr.
# ruff: noqa: T201, RUF100

from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import NoReturn

BLOCK_EXIT_CODE = 2

STATUS_DIR = Path(".claude") / "python-craft" / "sessions"  # under the home directory
_SESSION_ID = re.compile(r"^[A-Za-z0-9_-]{1,128}$")

MODES = ("off", "lite", "full")
DEFAULT_MODE = "full"
MODE_FILE = Path(".claude") / "python-craft.json"
_LITE_AND_FULL = frozenset({"lite", "full"})
_FULL_ONLY = frozenset({"full"})
# Which modes each hook runs in. Hooks not listed here always run.
HOOK_MODES: dict[str, frozenset[str]] = {
    "protect_files": frozenset(MODES),
    "guard_bash": frozenset(MODES),
    "session_context": _LITE_AND_FULL,
    "python_quality_gate": _LITE_AND_FULL,
    "security_gate": _LITE_AND_FULL,
    "secret_scan": _LITE_AND_FULL,
    "design_gate": _FULL_ONLY,
    "ai_gate": _FULL_ONLY,
    "framework_gate": _FULL_ONLY,
    "dependency_gate": _FULL_ONLY,
    "stop_quality_gate": _FULL_ONLY,
    "skill_gate": _FULL_ONLY,
}
CLAUDE, CURSOR, COPILOT = "claude", "cursor", "copilot"
DIALECTS = (CLAUDE, CURSOR, COPILOT)
# Copilot runtime and Claude-format names of the tools that change files.
COPILOT_EDIT_TOOLS = frozenset(
    {"create", "edit", "str_replace_editor", "apply_patch", "Write", "Edit", "MultiEdit"}
)

# Codex edits files through apply_patch; the touched paths appear in these headers.
_PATCH_FILE_HEADER = re.compile(r"^\*\*\* (?:Add File|Update File|Move to): (.+)$", re.MULTILINE)


@dataclass(frozen=True)
class HookEvent:
    """Normalised view of a hook event from any supported tool."""

    raw: dict[str, object]
    dialect: str
    event_name: str = ""
    tool_name: str = ""
    file_paths: tuple[Path, ...] = ()
    command: str = ""
    cwd: Path = field(default_factory=Path.cwd)
    stop_hook_active: bool = False

    @property
    def python_files(self) -> tuple[Path, ...]:
        """Edited paths that are Python source or stub files."""
        return tuple(p for p in self.file_paths if p.suffix in {".py", ".pyi"})


def parse_dialect(argv: list[str]) -> str:
    """Read ``--dialect claude|cursor|copilot`` (or the ``--cursor`` shorthand) from ``argv``."""
    if "--cursor" in argv:
        return CURSOR
    if "--dialect" in argv:
        index = argv.index("--dialect")
        if index + 1 < len(argv) and argv[index + 1] in DIALECTS:
            return argv[index + 1]
    return CLAUDE


def read_event(argv: list[str] | None = None, stdin_text: str | None = None) -> HookEvent:
    """Parse the hook event from stdin (or ``stdin_text``) into a ``HookEvent``."""
    dialect = parse_dialect(sys.argv[1:] if argv is None else argv)
    text = sys.stdin.read() if stdin_text is None else stdin_text
    try:
        raw = json.loads(text) if text.strip() else {}
    except json.JSONDecodeError:
        raw = {}
    if not isinstance(raw, dict):
        raw = {}
    tool_input = raw.get("tool_input")
    tool_input = tool_input if isinstance(tool_input, dict) else {}
    cwd = _resolve_cwd(raw)
    script = Path(sys.argv[0]).stem
    if script in HOOK_MODES and craft_mode(cwd) not in HOOK_MODES[script]:
        sys.exit(0)  # switched off in the current mode
    tool_name = str(raw.get("tool_name", ""))
    is_read_only_tool = dialect == COPILOT and tool_name not in COPILOT_EDIT_TOOLS
    return HookEvent(
        raw=raw,
        dialect=dialect,
        event_name=str(raw.get("hook_event_name", "")),
        tool_name=tool_name,
        file_paths=() if is_read_only_tool else _file_paths(raw, tool_input, cwd),
        command=_command(raw, tool_input),
        cwd=cwd,
        stop_hook_active=bool(raw.get("stop_hook_active", False)),
    )


def craft_mode(cwd: Path) -> str:
    """The active mode: ``PYCRAFT_MODE``, else the nearest ``.claude/python-craft.json``.

    The file is looked up in ``cwd`` and its parents, then in the home directory,
    so a project setting wins over the user-wide one. Anything unreadable or
    unknown means the default, ``full``.
    """
    from_env = os.environ.get("PYCRAFT_MODE", "").strip().lower()
    if from_env in MODES:
        return from_env
    for base in (cwd, *cwd.parents, Path.home()):
        if mode := _mode_in(base / MODE_FILE):
            return mode
    return DEFAULT_MODE


def _mode_in(path: Path) -> str | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    mode = data.get("mode") if isinstance(data, dict) else None
    return mode if mode in MODES else None


def _resolve_cwd(raw: dict[str, object]) -> Path:
    if isinstance(raw.get("cwd"), str) and raw["cwd"]:
        return Path(str(raw["cwd"]))
    roots = raw.get("workspace_roots")  # Cursor
    if isinstance(roots, list) and roots and isinstance(roots[0], str):
        return Path(roots[0])
    for variable in ("CLAUDE_PROJECT_DIR", "CURSOR_PROJECT_DIR"):
        if value := os.environ.get(variable):
            return Path(value)
    return Path.cwd()


def _file_paths(
    raw: dict[str, object], tool_input: dict[str, object], cwd: Path
) -> tuple[Path, ...]:
    candidates: list[str] = []
    for key in ("file_path", "path", "notebook_path"):
        for source in (tool_input, raw):  # Claude/Codex nest it; Cursor puts it top-level
            value = source.get(key)
            if isinstance(value, str) and value:
                candidates.append(value)
    for key in ("input", "patch", "command"):
        value = tool_input.get(key)
        if isinstance(value, str) and "*** Begin Patch" in value:
            candidates += _PATCH_FILE_HEADER.findall(value)
    paths: list[Path] = []
    for candidate in dict.fromkeys(c.strip() for c in candidates):
        path = Path(candidate)
        paths.append(path if path.is_absolute() else cwd / path)
    return tuple(paths)


def _command(raw: dict[str, object], tool_input: dict[str, object]) -> str:
    for value in (tool_input.get("command"), tool_input.get("cmd"), raw.get("command")):
        if isinstance(value, list):
            return shlex.join(str(part) for part in value)
        if isinstance(value, str) and "*** Begin Patch" not in value:
            return value
    return ""


# ------------------------------------------------------------------ answers


def record_status(event: HookEvent, kind: str, message: str) -> None:
    """Note this hook's answer in the session's status file, for the python-craft panel.

    ``~/.claude/python-craft/sessions/<session_id>.json`` keeps a count per hook
    and the last answer. Best effort: any failure is ignored.
    """
    session_id = event.raw.get("session_id")
    if not isinstance(session_id, str) or not _SESSION_ID.match(session_id):
        return
    try:
        path = Path.home() / STATUS_DIR / f"{session_id}.json"
        try:
            status = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            status = {}
        if not isinstance(status, dict):
            status = {}
        hook = Path(sys.argv[0]).stem
        saved = status.get("counts")
        counts: dict[str, int] = saved if isinstance(saved, dict) else {}
        counts[hook] = int(counts.get(hook, 0)) + 1
        first_line = next((line for line in message.splitlines() if line.strip()), "")
        status.update(
            counts=counts,
            last={"hook": hook, "kind": kind, "summary": first_line[:200], "at": time.time()},
        )
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(status), encoding="utf-8")
    except (OSError, ValueError, TypeError):
        return


def allow() -> NoReturn:
    """Let the action proceed silently."""
    sys.exit(0)


def deny(event: HookEvent, reason: str) -> NoReturn:
    """Block a pending action (pre-tool hooks) and tell the agent why."""
    record_status(event, "blocked", reason)
    if event.dialect == CURSOR:
        print(json.dumps({"permission": "deny", "user_message": reason, "agent_message": reason}))
        sys.exit(0)
    if event.dialect == COPILOT:
        print(json.dumps({"permissionDecision": "deny", "permissionDecisionReason": reason}))
        sys.exit(0)
    print(reason, file=sys.stderr)
    sys.exit(BLOCK_EXIT_CODE)


def feedback(event: HookEvent, message: str) -> NoReturn:
    """Report a problem after an action so the agent fixes it (post-edit hooks)."""
    record_status(event, "findings", message)
    if event.dialect == COPILOT:
        # Copilot shows a post-tool hook's stderr to the user only; the model reads this.
        print(json.dumps({"additionalContext": message}))
        sys.exit(0)
    print(message, file=sys.stderr)
    # Cursor's afterFileEdit has no blocking channel; stderr is shown in its hook log.
    sys.exit(0 if event.dialect == CURSOR else BLOCK_EXIT_CODE)


def add_context(event: HookEvent, text: str) -> NoReturn:
    """Give the agent background information at session start, then allow."""
    if event.dialect == COPILOT:
        print(json.dumps({"additionalContext": text}))
    else:
        print(text)
    sys.exit(0)


def keep_working(event: HookEvent, reason: str) -> NoReturn:
    """Ask the agent to continue instead of stopping (Stop hooks)."""
    record_status(event, "keep-working", reason)
    if event.dialect == CURSOR:
        print(json.dumps({"followup_message": reason}))
    else:
        print(json.dumps({"decision": "block", "reason": reason}))
    sys.exit(0)


# ------------------------------------------------------------------ tools


def tool_command(project_dir: Path, tool: str) -> list[str] | None:
    """Return how to run ``tool``: via ``uv run`` in uv projects, else from PATH."""
    if (project_dir / "uv.lock").is_file() and shutil.which("uv"):
        return ["uv", "run", "--quiet", tool]
    if found := shutil.which(tool):
        return [found]
    return None


def run(cmd: list[str], cwd: Path, timeout: float = 120) -> subprocess.CompletedProcess[str]:
    """Run a trusted local tool without a shell; never raises on failure or timeout."""
    try:
        return subprocess.run(  # noqa: S603 - fixed tool names, no shell, no user input
            cmd, cwd=cwd, capture_output=True, text=True, check=False, timeout=timeout
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return subprocess.CompletedProcess(cmd, returncode=0, stdout="", stderr=f"skipped: {exc}")


def tail(text: str, max_lines: int = 40) -> str:
    """Last ``max_lines`` lines of ``text``, to keep agent feedback short."""
    lines = text.strip().splitlines()
    return "\n".join(lines[-max_lines:])

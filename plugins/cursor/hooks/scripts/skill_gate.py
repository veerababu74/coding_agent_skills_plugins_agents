#!/usr/bin/env python3
"""Pre-edit hook: load a python-craft skill before the first Python edit of a session.

Claude loads a skill only when it decides a request matches, and it often
starts coding without one. This hook reads the session transcript and blocks
the first edit of a ``.py`` file until a python-craft skill has been loaded
(with the Skill tool or a ``/python-craft:<skill>`` command). The block names
the skill that fits the file, so Claude loads it and retries on its own.

It fails open: no transcript, an unreadable one, a transcript that is not Claude
Code's, or three refusals in one session all let the edit through.

Turn it off with ``/python-craft:mode lite`` (or ``off``), ``PYCRAFT_MODE=lite``,
or ``PYCRAFT_SKILL_GATE=off``.

Events: Claude Code ``PreToolUse`` (Write|Edit|MultiEdit). Other tools: allowed.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

from _hooklib import CLAUDE, HookEvent, allow, deny, read_event

MARKER = "python-craft skill check"
MAX_REFUSALS = 3
SKILL_TOOL_USE = re.compile(
    r'"name"\s*:\s*"Skill".{0,300}?"skill"\s*:\s*"(?:python-craft:)?python-[a-z-]+"', re.DOTALL
)
SKILL_COMMAND = re.compile(r"<command-name>/?(?:python-craft:)?python-[a-z-]+</command-name>")
CLAUDE_TRANSCRIPT = re.compile(r'"type"\s*:\s*"(?:assistant|user)"')

# First match wins: (skill, pattern on the path, pattern on the new code).
SUGGESTIONS: tuple[tuple[str, re.Pattern[str] | None, re.Pattern[str] | None], ...] = (
    ("python-testing", re.compile(r"(^|/)tests?/|(^|/)(test_[^/]*|conftest)\.py$"), None),
    (
        "python-rest-api",
        re.compile(r"(^|/)(api|routers?|routes|views|endpoints)(/|\.py$)|(router|views)\.py$"),
        re.compile(
            r"APIRouter|@(app|router|bp|blueprint)\.(get|post|put|patch|delete|route)\b"
            r"|from flask import|rest_framework|FastAPI\("
        ),
    ),
    (
        "python-langchain-langgraph",
        None,
        re.compile(r"\b(langchain|langgraph)\b"),
    ),
    ("python-google-adk", None, re.compile(r"google\.adk")),
    (
        "python-sqlalchemy",
        re.compile(r"(^|/)(models|orm|repositories|migrations)(/|\.py$)"),
        re.compile(r"\bsqlalchemy\b|mapped_column|\balembic\b"),
    ),
    (
        "python-pydantic",
        re.compile(r"(^|/)(schemas?|settings|config)(/|\.py$)"),
        re.compile(r"\bpydantic\b|BaseModel|BaseSettings"),
    ),
    (
        "python-security",
        re.compile(r"(^|/)(auth\w*|security|permissions?)(/|\.py$)"),
        re.compile(r"\bjwt\b|password|passlib|argon2|bcrypt"),
    ),
    ("python-llm-apps", None, re.compile(r"\b(anthropic|openai|litellm)\b")),
    ("python-async", None, re.compile(r"\basync def\b|\basyncio\b|AsyncClient|aiohttp")),
)
FALLBACK = "python-production-code"


def suggest(path: Path, code: str) -> str:
    """The skill that fits ``path`` and the code being written."""
    posix = path.as_posix()
    for skill, path_pattern, code_pattern in SUGGESTIONS:
        if (path_pattern and path_pattern.search(posix)) or (
            code_pattern and code_pattern.search(code)
        ):
            return skill
    return FALLBACK


def new_code(event: HookEvent) -> str:
    """The text the edit adds: Write content, Edit new_string, MultiEdit edits."""
    tool_input = event.raw.get("tool_input")
    if not isinstance(tool_input, dict):
        return ""
    parts = [tool_input.get("content"), tool_input.get("new_string")]
    edits = tool_input.get("edits")
    if isinstance(edits, list):
        parts += [edit.get("new_string") for edit in edits if isinstance(edit, dict)]
    return "\n".join(part for part in parts if isinstance(part, str))


def transcript_text(event: HookEvent) -> str | None:
    """The session transcript, or ``None`` when it can't be used."""
    path = event.raw.get("transcript_path")
    if not isinstance(path, str) or not path:
        return None
    try:
        text = Path(path).expanduser().read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return None
    return text if CLAUDE_TRANSCRIPT.search(text) else None


def skill_loaded(transcript: str) -> bool:
    """True once any python-craft skill was loaded in this session."""
    return bool(SKILL_TOOL_USE.search(transcript) or SKILL_COMMAND.search(transcript))


def main() -> None:
    """Block the first Python edit until a python-craft skill is loaded."""
    event = read_event()
    if event.dialect != CLAUDE or os.environ.get("PYCRAFT_SKILL_GATE", "").lower() == "off":
        allow()
    if not event.python_files:
        allow()
    transcript = transcript_text(event)
    if transcript is None or skill_loaded(transcript) or transcript.count(MARKER) >= MAX_REFUSALS:
        allow()
    target = event.python_files[0]
    skill = suggest(target, new_code(event))
    deny(
        event,
        f"[{MARKER}] No python-craft skill is loaded in this session yet. Before this first "
        f"Python edit, call the Skill tool with `python-craft:{skill}` (or `{skill}` if the kit "
        f"was installed per project); it fits {target.name}. Pick another python-craft skill if "
        "one fits better, then redo this edit. The user can turn this check off with "
        "/python-craft:mode lite or PYCRAFT_SKILL_GATE=off.",
    )


if __name__ == "__main__":
    main()

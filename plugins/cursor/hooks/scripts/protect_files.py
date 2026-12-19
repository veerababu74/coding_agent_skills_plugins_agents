#!/usr/bin/env python3
"""Pre-edit hook: stop the agent from editing files it should never touch by hand.

Blocked:
* secrets: ``.env`` files (templates such as ``.env.example`` are allowed),
  private keys and certificates, credential files;
* generated lock files: change dependencies with the package manager instead;
* git internals;
* already-committed database migrations (Django, Alembic): add a new one.

Set ``PYCRAFT_ALLOW_PROTECTED=1`` to bypass deliberately.

Events: Claude Code/Codex ``PreToolUse`` (Write|Edit|MultiEdit|apply_patch).
"""

import os
from fnmatch import fnmatch
from pathlib import Path

from _hooklib import HookEvent, allow, deny, read_event, run

ENV_TEMPLATES = frozenset({".env.example", ".env.sample", ".env.template", ".env.dist"})
SECRET_PATTERNS = (
    "*.pem", "*.key", "*.p12", "*.pfx", "id_rsa*", "id_ed25519*",
    "credentials*.json", "service-account*.json", "secrets.*", ".netrc", ".pypirc",
)  # fmt: skip
LOCK_FILES = {
    "uv.lock": "uv add/remove/lock",
    "poetry.lock": "poetry add/remove/lock",
    "Pipfile.lock": "pipenv install/lock",
    "pdm.lock": "pdm add/remove/lock",
}
MIGRATION_DIRS = ("migrations", "versions")  # Django apps, Alembic


def protection_reason(path: Path, event: HookEvent) -> str | None:
    """Return why ``path`` is protected, or ``None`` if editing it is fine."""
    name = path.name
    if (name == ".env" or name.startswith(".env.")) and name not in ENV_TEMPLATES:
        return f"{name} holds secrets. Edit .env.example and ask the user to update {name}."
    if any(fnmatch(name, pattern) for pattern in SECRET_PATTERNS):
        return f"{name} looks like a secret or credential file; never edit or create it."
    if name in LOCK_FILES:
        return f"{name} is generated. Use `{LOCK_FILES[name]}` instead of editing it."
    if ".git" in path.parts:
        return "Files inside .git/ must only be changed through git commands."
    if _is_committed_migration(path, event):
        return (
            f"{name} is a committed migration that may already be applied. "
            "Create a new migration instead of editing it."
        )
    return None


def _is_committed_migration(path: Path, event: HookEvent) -> bool:
    if path.suffix != ".py" or path.name == "__init__.py" or path.parent.name not in MIGRATION_DIRS:
        return False
    if not path.is_file():
        return False  # new migration files are fine
    result = run(["git", "ls-files", "--error-unmatch", str(path)], event.cwd, timeout=10)
    return result.returncode == 0


def main() -> None:
    """Deny the edit if any target file is protected."""
    event = read_event()
    if os.environ.get("PYCRAFT_ALLOW_PROTECTED") == "1":
        allow()
    for path in event.file_paths:
        if reason := protection_reason(path, event):
            deny(event, f"Blocked edit of {path}: {reason}")
    allow()


if __name__ == "__main__":
    main()

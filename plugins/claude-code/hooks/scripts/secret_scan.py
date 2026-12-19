#!/usr/bin/env python3
"""Post-edit hook: catch hard-coded secrets in files the agent just wrote.

Secrets belong in environment variables or a secret manager, read through the
typed settings object. Findings are sent back to the agent to fix; values are
never echoed in full.

Events: Claude Code/Codex ``PostToolUse`` (Write|Edit|MultiEdit|apply_patch),
Cursor ``afterFileEdit``.
"""

import re
from pathlib import Path

from _hooklib import allow, feedback, read_event

MAX_FILE_BYTES = 1_000_000
SKIPPED_SUFFIXES = frozenset({".lock", ".svg", ".png", ".jpg", ".gif", ".ico", ".pdf", ".zip"})
SKIPPED_NAMES = frozenset({".env.example", ".env.sample", ".env.template"})

DETECTORS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("AWS access key id", re.compile(r"\b(AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("private key", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA |PGP )?PRIVATE KEY")),
    ("GitHub token", re.compile(r"\b(ghp|gho|ghu|ghs|ghr|github_pat)_[A-Za-z0-9_]{20,}\b")),
    ("Slack token", re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}\b")),
    ("Stripe live key", re.compile(r"\b[sr]k_live_[A-Za-z0-9]{16,}\b")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b")),
    ("OpenAI/Anthropic-style key", re.compile(r"\bsk-(?:ant-|proj-)?[A-Za-z0-9_\-]{24,}\b")),
    ("JWT", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b")),
    (
        "credentials in URL",
        re.compile(r"\b[a-z][a-z0-9+.-]*://[^\s:/@]+:[^\s@/]{3,}@[^\s]+", re.IGNORECASE),
    ),
    (
        "hard-coded secret assignment",
        re.compile(
            r"""(?ix)\b[\w-]*(password|passwd|secret|api[_-]?key|access[_-]?token|auth[_-]?token)[\w-]*
                \s*[:=]\s*["']([^"'\s]{8,})["']"""
        ),
    ),
)

# Obvious placeholders and test values that are not real secrets.
PLACEHOLDER = re.compile(
    r"(?i)(changeme|change-me|example|placeholder|dummy|fake|test|sample|your[_-]|xxx|\*\*\*|<.+>|\$\{|\{\{)"
)


def scan(text: str) -> list[str]:
    """Return ``line N: kind`` for each likely secret in ``text``."""
    findings: list[str] = []
    for number, line in enumerate(text.splitlines(), start=1):
        if "pycraft: allow-secret" in line:  # explicit, reviewable opt-out
            continue
        for kind, pattern in DETECTORS:
            match = pattern.search(line)
            if match and not PLACEHOLDER.search(match.group(0)):
                findings.append(f"line {number}: {kind}")
                break
    return findings


def should_scan(path: Path) -> bool:
    """Skip binaries, lock files, env templates and very large files."""
    return (
        path.is_file()
        and path.suffix not in SKIPPED_SUFFIXES
        and path.name not in SKIPPED_NAMES
        and path.stat().st_size <= MAX_FILE_BYTES
    )


def main() -> None:
    """Report likely secrets in the edited files."""
    event = read_event()
    report: list[str] = []
    for path in filter(should_scan, event.file_paths):
        try:
            findings = scan(path.read_text(encoding="utf-8", errors="ignore"))
        except OSError:
            continue
        report += [f"{path}: {finding}" for finding in findings]
    if not report:
        allow()
    feedback(
        event,
        "Possible hard-coded secrets. Move them to environment variables read via the settings "
        "object, or mark a false positive with `# pycraft: allow-secret`:\n" + "\n".join(report),
    )


if __name__ == "__main__":
    main()

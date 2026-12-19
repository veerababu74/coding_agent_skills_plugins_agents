#!/usr/bin/env python3
"""Stop hook: before the agent declares "done", run the project's quality gates.

If Python or dependency files changed (per ``git status``), runs:

==========  ==============================================================
ruff        lint (whole project)
mypy        type check
pytest      tests (with the project's coverage threshold, if configured)
design      SOLID/design check on the changed source files
security    security check on the changed source files
ai          LLM-code check (timeouts, model ids, agent loops) on changed files
frameworks  SQLAlchemy/Pydantic/LangChain/LangGraph/ADK check on changed files
tests       every changed source module is imported by at least one test
docs        the changed packages' doc pages exist, are complete and current
deps        dependency check + pip-audit, only when dependency files changed
==========  ==============================================================

Failures are sent back and the agent keeps working. It runs at most once per
stop attempt (``stop_hook_active`` prevents loops) and skips tools that
aren't installed.

Configure with ``PYCRAFT_STOP_CHECKS`` (comma-separated subset of the above;
``off`` disables the hook).

Events: Claude Code/Codex ``Stop``, Cursor ``stop``.
"""

import os
from collections.abc import Callable
from pathlib import Path

import ai_check
import design_check
import framework_check
import module_docs
import security_check
from _hooklib import allow, keep_working, read_event, run, tail, tool_command
from dependency_check import check_files, default_index
from quality_report import untested_modules

DEFAULT_CHECKS = "ruff,mypy,pytest,design,security,ai,frameworks,tests,docs,deps"
TOOL_DIRS = frozenset({".claude", ".codex", ".cursor", ".agents"})
TEST_DIRS = frozenset({"tests", "test"})
CHECK_ARGS: dict[str, list[str]] = {
    "ruff": ["check", "."],
    "mypy": [],  # files come from [tool.mypy] in pyproject.toml
    "pytest": ["-q", "-x", "--no-header", "-p", "no:cacheprovider"],
}
CHECK_TIMEOUT_SECONDS = 300


def changed_files(project_dir: Path) -> list[Path] | None:
    """Modified/added files per git; ``None`` when git is unavailable."""
    result = run(["git", "status", "--porcelain", "-uall"], project_dir, timeout=15)
    if result.returncode != 0 or result.stderr.startswith("skipped"):
        return None
    paths = [line[3:].split(" -> ")[-1].strip('"') for line in result.stdout.splitlines()]
    return [project_dir / path for path in paths if (project_dir / path).is_file()]


def is_test(path: Path, project_dir: Path) -> bool:
    """Test modules and anything under a tests/ directory."""
    parts = set(path.relative_to(project_dir).parts) if path.is_absolute() else set(path.parts)
    return bool(TEST_DIRS & parts) or path.name.startswith("test_") or path.name == "conftest.py"


def source_targets(project_dir: Path, changed: list[Path] | None) -> list[Path]:
    """Changed non-test Python files (the whole project when git is unavailable)."""
    if changed is None:
        return [project_dir]
    return [
        p
        for p in changed
        if p.suffix in {".py", ".pyi"}
        and not is_test(p, project_dir)
        and not is_tool_file(p, project_dir)
    ]


def is_tool_file(path: Path, project_dir: Path) -> bool:
    """Files the AI tools own (installed hooks, skills), not project source."""
    try:
        parts = path.resolve().relative_to(project_dir.resolve()).parts
    except ValueError:
        return False
    return bool(parts) and parts[0] in TOOL_DIRS


def design_failures(project_dir: Path, targets: list[Path]) -> str | None:
    """SOLID/design findings for the target files."""
    config = design_check.load_config(project_dir)
    findings = design_check.check_paths(targets, config) if targets else []
    return "\n".join(f.as_text() for f in findings) or None


def security_failures(project_dir: Path, targets: list[Path]) -> str | None:
    """Security findings for the target files."""
    config = security_check.load_security_config(project_dir)
    findings = security_check.check_paths(targets, config) if targets else []
    return "\n".join(f.as_text() for f in findings) or None


def ai_failures(project_dir: Path, targets: list[Path]) -> str | None:
    """LLM-code findings for the target files."""
    config = ai_check.load_ai_config(project_dir)
    findings = ai_check.check_paths(targets, config) if targets else []
    return "\n".join(f.as_text() for f in findings) or None


def framework_failures(project_dir: Path, targets: list[Path]) -> str | None:
    """Outdated or fragile framework use in the target files."""
    config = framework_check.load_framework_config(project_dir)
    findings = framework_check.check_paths(targets, config) if targets else []
    return "\n".join(f.as_text() for f in findings) or None


def docs_failures(project_dir: Path, targets: list[Path]) -> str | None:
    """Missing, incomplete or stale module documentation for the changed packages."""
    config = module_docs.load_docs_config(project_dir)
    findings = module_docs.check_paths(targets, config) if targets else []
    return "\n".join(f.as_text() for f in findings) or None


def untested_failures(project_dir: Path, targets: list[Path]) -> str | None:
    """Changed modules with code that no test file mentions by module name."""
    files = [t for t in targets if t.is_file()]
    if not (missing := untested_modules(project_dir, files)):
        return None
    header = "No test imports these changed modules; add tests (python-testing skill):"
    return "\n".join([header, *(f"  {m}" for m in missing)])


def dependency_failures(project_dir: Path, changed: list[Path] | None) -> str | None:
    """Outdated/vulnerable dependencies, only when dependency files changed."""
    names = {"pyproject.toml", "uv.lock"}
    touched = changed is not None and any(
        p.name in names or (p.name.startswith("requirements") and p.suffix == ".txt")
        for p in changed
    )
    if not touched:
        return None
    pyproject = project_dir / "pyproject.toml"
    report = [f.as_text() for f in check_files([pyproject], default_index())]
    if audit := tool_command(project_dir, "pip-audit"):
        result = run([*audit, "--skip-editable"], project_dir, timeout=CHECK_TIMEOUT_SECONDS)
        if result.returncode != 0 and not result.stderr.startswith("skipped"):
            report.append(tail(result.stdout + result.stderr, 20))
    return "\n".join(report) or None


def tool_failures(project_dir: Path, requested: set[str]) -> list[str]:
    """Run ruff/mypy/pytest (those requested and installed)."""
    failures = []
    for check in (c for c in CHECK_ARGS if c in requested):
        command = tool_command(project_dir, check)
        if command is None:
            continue
        result = run([*command, *CHECK_ARGS[check]], project_dir, timeout=CHECK_TIMEOUT_SECONDS)
        if result.returncode != 0:
            failures.append(f"## {check} failed\n{tail(result.stdout + result.stderr, 30)}")
    return failures


Analysis = Callable[[Path, list[Path], list[Path] | None], str | None]
ANALYSES: dict[str, tuple[str, Analysis]] = {  # check name -> (report title, analysis)
    "security": ("security check failed", lambda p, targets, _: security_failures(p, targets)),
    "ai": ("AI/LLM check failed", lambda p, targets, _: ai_failures(p, targets)),
    "frameworks": (
        "framework check failed",
        lambda p, targets, _: framework_failures(p, targets),
    ),
    "design": ("design check failed (SOLID / patterns)", lambda p, t, _: design_failures(p, t)),
    "tests": ("missing tests", lambda p, targets, _: untested_failures(p, targets)),
    "docs": ("module docs missing or stale", lambda p, targets, _: docs_failures(p, targets)),
    "deps": ("dependency check failed", lambda p, _, changed: dependency_failures(p, changed)),
}


def analysis_failures(project: Path, changed: list[Path] | None, requested: set[str]) -> list[str]:
    """Run the requested in-process analyses (security first)."""
    targets = source_targets(project, changed)
    failures = []
    for name, (title, analyse) in ANALYSES.items():
        if name in requested and (result := analyse(project, targets, changed)):
            failures.append(f"## {title}\n{tail(result, 30)}")
    return failures


def main() -> None:
    """Run configured checks and ask the agent to fix failures."""
    event = read_event()
    checks = os.environ.get("PYCRAFT_STOP_CHECKS", DEFAULT_CHECKS)
    project = event.cwd
    if (
        event.stop_hook_active
        or checks.strip().lower() == "off"
        or not (project / "pyproject.toml").is_file()
    ):
        allow()
    changed = changed_files(project)
    if changed == []:
        allow()
    requested = {c.strip() for c in checks.split(",")}
    failures = analysis_failures(project, changed, requested) + tool_failures(project, requested)
    if failures:
        keep_working(
            event,
            "Quality gates failed. Fix these before finishing (security first):\n\n"
            + "\n\n".join(failures),
        )
    allow()


if __name__ == "__main__":
    main()

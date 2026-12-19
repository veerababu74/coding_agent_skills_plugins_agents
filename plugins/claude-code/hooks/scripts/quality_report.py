#!/usr/bin/env python3
"""Quality report: one prioritised list of everything wrong with a Python project.

The starting point of the ``/python-fix`` workflow. Runs every check the kit
knows and orders the results by what to fix first:

1. security       security_check + ruff's bandit rules (S)
2. dependencies   outdated / vulnerable packages (PyPI) + pip-audit
3. tests          failing tests and coverage below the project's threshold
4. untested       source modules that no test imports
5. ai             LLM-code findings (ai_check)
6. frameworks     outdated SQLAlchemy/Pydantic/LangChain/LangGraph/ADK use (framework_check)
7. design         SOLID / design-pattern findings (design_check)
8. types          mypy
9. style          the rest of ruff
10. docs          module documentation missing, incomplete or stale (module_docs)

Usage::

    python quality_report.py                 # report for the current project
    python quality_report.py path/to/project --offline --json

Exit code 1 when anything is found. Tools that aren't installed are reported
as skipped, never as passing. Stdlib only.
"""

# CLI output goes to stdout by design.
# ruff: noqa: T201, RUF100

from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from collections.abc import Iterable
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Protocol

import ai_check
import design_check
import framework_check
import module_docs
import security_check
from _hooklib import run, tool_command
from dependency_check import check_files, default_index, default_targets

TEST_DIRS = frozenset({"tests", "test"})
NOT_TESTABLE = frozenset({
    "__init__.py", "__main__.py", "conftest.py", "manage.py", "wsgi.py", "asgi.py",
    "settings.py", "bootstrap.py", "main.py",
})  # fmt: skip
TOOL_TIMEOUT_SECONDS = 600
MAX_ITEMS = 40
LOCATION = re.compile(r".+:\d+:\d+:? ")  # path:line:col, as linters print it


@dataclass
class Section:
    """The result of one probe."""

    priority: int
    name: str
    fix_with: str
    items: list[str] = field(default_factory=list)
    skipped: str = ""

    @property
    def failed(self) -> bool:
        """True when the probe found something."""
        return bool(self.items)


@dataclass(frozen=True)
class Project:
    """What the probes need to know about the project under analysis."""

    root: Path
    offline: bool = False

    @property
    def source_roots(self) -> list[Path]:
        """``src/`` when present, else the project root."""
        src = self.root / "src"
        return [src] if src.is_dir() else [self.root]

    def tool(self, name: str) -> list[str] | None:
        """How to run a tool here (``uv run`` in uv projects)."""
        return tool_command(self.root, name)


class Probe(Protocol):
    """One kind of check (Strategy); register it in PROBES."""

    def run(self, project: Project) -> Section:
        """Inspect ``project`` and return a section of the report."""
        ...


# ------------------------------------------------------------------ helpers


def is_test_file(path: Path) -> bool:
    """Test modules and anything under a tests/ directory."""
    return bool(TEST_DIRS & set(path.parts)) or path.name.startswith("test_")


def _is_stub(function: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    """Body is only a docstring, ``...`` or ``pass``."""
    return all(
        isinstance(statement, ast.Pass)
        or (isinstance(statement, ast.Expr) and isinstance(statement.value, ast.Constant))
        for statement in function.body
    )


def has_behaviour(source: str) -> bool:
    """True when a module has a function or a non-Protocol class with real methods.

    Modules of Protocols, exception classes, constants or plain data
    declarations have nothing to test on their own.
    """
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return True  # let the test run surface it
    functions = (ast.FunctionDef, ast.AsyncFunctionDef)
    for node in tree.body:
        if isinstance(node, functions):
            return True
        if isinstance(node, ast.ClassDef) and not any(
            design_check.dotted_name(base).endswith("Protocol") for base in node.bases
        ):
            methods = [n for n in node.body if isinstance(n, functions)]
            if any(not _is_stub(method) for method in methods):
                return True
    return False


def module_name(path: Path, root: Path) -> str:
    """Dotted import name of ``path`` (``src/`` layout aware)."""
    parts = list(path.relative_to(root).with_suffix("").parts)
    if parts and parts[0] == "src":
        parts = parts[1:]
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def package_of(path: Path, root: Path) -> list[str]:
    """Package that relative imports in ``path`` start from."""
    parts = module_name(path, root).split(".")
    return parts if path.name == "__init__.py" else parts[:-1]


def imported_names(source: str, package: list[str]) -> set[str]:
    """Every dotted name an ``import`` in ``source`` may refer to (relative ones resolved)."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return set()
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = package[: len(package) - node.level + 1] if node.level else []
            module = ".".join([*base, *(node.module or "").split(".")]).strip(".")
            names.add(module)
            names.update(f"{module}.{alias.name}".strip(".") for alias in node.names)
    return names


def project_files(root: Path) -> list[Path]:
    """Python files of the project, without virtualenvs and tool caches."""
    skip = {".venv", "venv", ".git", "node_modules", ".tox", "build", "dist"}
    return [p for p in root.rglob("*.py") if not skip & set(p.relative_to(root).parts)]


def reached_modules(root: Path) -> set[Path]:
    """Source files a test imports, directly or through the modules it imports."""
    files = project_files(root)
    tests = [f for f in files if is_test_file(f.relative_to(root)) or f.name == "conftest.py"]
    modules = {module_name(f, root): f for f in files if f not in tests}
    pending = list(tests)
    reached: set[Path] = set()
    while pending:
        file = pending.pop()
        source = file.read_text(encoding="utf-8", errors="ignore")
        for imported in imported_names(source, package_of(file, root)):
            target = _resolve(imported, modules)
            if target is not None and target not in reached:
                reached.add(target)
                pending.append(target)
    return reached


def _resolve(name: str, modules: dict[str, Path]) -> Path | None:
    """The module ``name`` refers to (``pkg.mod.Class`` -> ``pkg.mod``)."""
    parts = name.split(".")
    while parts:
        if (found := modules.get(".".join(parts))) is not None:
            return found
        parts.pop()
    return None


def untested_modules(root: Path, candidates: Iterable[Path]) -> list[str]:
    """Candidate modules with behaviour that no test reaches through its imports."""
    reached = reached_modules(root)
    return [
        str(path.relative_to(root))
        for path in candidates
        if path.is_file()
        and path.suffix == ".py"
        and path.name not in NOT_TESTABLE
        and path not in reached
        and not is_test_file(path.relative_to(root))
        and has_behaviour(path.read_text(encoding="utf-8", errors="ignore"))
    ]


def tool_section(project: Project, section: Section, tool: str, args: list[str]) -> Section:
    """Run a command-line tool and put its non-empty output lines in ``section``."""
    command = project.tool(tool)
    if command is None:
        section.skipped = f"{tool} not installed"
        return section
    result = run([*command, *args], project.root, timeout=TOOL_TIMEOUT_SECONDS)
    if result.stderr.startswith("skipped"):
        section.skipped = result.stderr
    elif result.returncode != 0:
        output = (result.stdout + result.stderr).strip().splitlines()
        section.items = [line for line in output if line.strip()]
    return section


# ------------------------------------------------------------------ probes


class SecurityProbe:
    """security_check findings plus ruff's bandit (S) rules."""

    def run(self, project: Project) -> Section:
        """Both checks on non-test source."""
        section = Section(1, "security", "python-security skill, security-auditor agent")
        config = security_check.load_security_config(project.root)
        findings = security_check.check_paths(project.source_roots, config)
        section.items = [f.as_text() for f in findings]
        ruff = tool_section(project, Section(1, "", ""), "ruff", RUFF_SECURITY_ARGS)
        section.items += [line for line in ruff.items if LOCATION.match(line)]
        return section


RUFF_SECURITY_ARGS = [
    "check", "--select", "S", "--output-format=concise", "--no-fix",
    "--extend-exclude", "tests,test", ".",
]  # fmt: skip


class DependencyProbe:
    """Outdated or vulnerable dependencies (skipped with ``--offline``)."""

    def run(self, project: Project) -> Section:
        """dependency_check against PyPI, then pip-audit when installed."""
        section = Section(2, "dependencies", "python-dependencies skill")
        if project.offline:
            section.skipped = "offline"
            return section
        index = default_index()
        section.items = [f.as_text() for f in check_files(default_targets(project.root), index)]
        audit = tool_section(project, Section(2, "", ""), "pip-audit", ["--skip-editable"])
        section.items += audit.items
        if not index.reachable:
            section.skipped = "PyPI unreachable"
        return section


class TestProbe:
    """Failing tests or coverage below the threshold in the project's pytest config."""

    def run(self, project: Project) -> Section:
        """``pytest -q``; failure lines only."""
        section = tool_section(
            project,
            Section(3, "tests", "python-testing skill, test-engineer / debugger agents"),
            "pytest",
            ["-q", "--no-header", "-p", "no:cacheprovider"],
        )
        keep = ("FAILED", "ERROR", "Required test coverage", "failed", "error")
        section.items = [line for line in section.items if any(k in line for k in keep)]
        return section


class UntestedProbe:
    """Source modules that no test imports."""

    def run(self, project: Project) -> Section:
        """Every non-test module with code needs a test that mentions it."""
        section = Section(4, "untested", "python-testing skill, test-engineer agent")
        files = [f for root in project.source_roots for f in root.rglob("*.py")]
        files = [f for f in files if ".venv" not in f.parts]
        section.items = [f"{m}: no test imports this module" for m in untested_modules(
            project.root, files
        )]  # fmt: skip
        return section


class AIProbe:
    """LLM-code findings (timeouts, model ids, unbounded loops, stop_reason...)."""

    def run(self, project: Project) -> Section:
        """ai_check over the source roots."""
        section = Section(5, "ai", "python-llm-apps skill, ai-architect agent")
        config = ai_check.load_ai_config(project.root)
        section.items = [f.as_text() for f in ai_check.check_paths(project.source_roots, config)]
        return section


class FrameworkProbe:
    """Outdated or fragile framework use (SQLAlchemy 1.x, Pydantic v1, LangChain 0.x...)."""

    def run(self, project: Project) -> Section:
        """framework_check over the source roots."""
        section = Section(
            6,
            "frameworks",
            "python-sqlalchemy / python-pydantic / python-langchain-langgraph / "
            "python-google-adk skills",
        )
        config = framework_check.load_framework_config(project.root)
        findings = framework_check.check_paths(project.source_roots, config)
        section.items = [f.as_text() for f in findings]
        return section


class DesignProbe:
    """SOLID / design-pattern findings."""

    def run(self, project: Project) -> Section:
        """design_check over the source roots."""
        section = Section(7, "design", "python-refactor skill, python-architect agent")
        config = design_check.load_config(project.root)
        findings = design_check.check_paths(project.source_roots, config)
        section.items = [f.as_text() for f in findings]
        return section


class TypesProbe:
    """mypy errors."""

    def run(self, project: Project) -> Section:
        """Mypy using the project's own configuration."""
        section = Section(8, "types", "python-production-code skill")
        section = tool_section(project, section, "mypy", [])
        section.items = [line for line in section.items if ": error:" in line]
        return section


class StyleProbe:
    """Remaining ruff findings (security rules are reported above)."""

    def run(self, project: Project) -> Section:
        """``ruff check`` without S rules."""
        section = Section(9, "style", "ruff check --fix; python-docs-comments skill")
        args = ["check", "--output-format=concise", "--no-fix", "--extend-ignore", "S", "."]
        section = tool_section(project, section, "ruff", args)
        section.items = [line for line in section.items if LOCATION.match(line)]
        return section


class DocsProbe:
    """Module documentation: a page per package, complete, with diagrams, not stale."""

    def run(self, project: Project) -> Section:
        """module_docs check over the whole project."""
        section = Section(10, "docs", "module_docs.py outline; python-module-docs skill")
        config = module_docs.load_docs_config(project.root)
        if not config.enabled:
            section.skipped = "disabled in [tool.pycraft.docs]"
            return section
        findings = module_docs.check_paths([project.root], config)
        section.items = [f.as_text() for f in findings]
        return section


PROBES: tuple[type[Probe], ...] = (
    SecurityProbe,
    DependencyProbe,
    TestProbe,
    UntestedProbe,
    AIProbe,
    FrameworkProbe,
    DesignProbe,
    TypesProbe,
    StyleProbe,
    DocsProbe,
)


# ------------------------------------------------------------------ report


def build_report(project: Project, probes: Iterable[Probe] | None = None) -> list[Section]:
    """Run every probe, highest priority first."""
    chosen = list(probes) if probes is not None else [probe() for probe in PROBES]
    sections = sorted((probe.run(project) for probe in chosen), key=lambda s: s.priority)
    prefix = f"{project.root}/"
    for section in sections:  # one path style: relative to the project
        section.items = [item.removeprefix(prefix) for item in section.items]
    return sections


def render_markdown(sections: list[Section]) -> str:
    """Human/agent-readable report with a fix plan."""
    failed = [s for s in sections if s.failed]
    lines = ["# Quality report", "", "| # | check | result | fix with |", "|---|---|---|---|"]
    for s in sections:
        result = f"skipped ({s.skipped})" if s.skipped and not s.failed else (
            f"**{len(s.items)} issue(s)**" if s.failed else "ok"
        )  # fmt: skip
        lines.append(f"| {s.priority} | {s.name} | {result} | {s.fix_with} |")
    for s in failed:
        lines += ["", f"## {s.priority}. {s.name} ({len(s.items)})", "", "```"]
        lines += s.items[:MAX_ITEMS]
        if len(s.items) > MAX_ITEMS:
            lines.append(f"... {len(s.items) - MAX_ITEMS} more")
        lines.append("```")
    if failed:
        order = " -> ".join(s.name for s in failed)
        lines += ["", f"**Fix plan:** {order}. Re-run this report after each step."]
    else:
        lines += ["", "All checks pass."]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    """CLI entry point; returns 1 when anything was found."""
    parser = argparse.ArgumentParser(description="Prioritised quality report.")
    parser.add_argument("project", nargs="?", type=Path, default=Path())
    parser.add_argument("--offline", action="store_true", help="skip the PyPI checks")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    args = parser.parse_args(argv)
    sections = build_report(Project(args.project.resolve(), offline=args.offline))
    if args.json:
        print(json.dumps([asdict(s) for s in sections], indent=2))
    else:
        print(render_markdown(sections))
    return 1 if any(s.failed for s in sections) else 0


if __name__ == "__main__":
    sys.exit(main())

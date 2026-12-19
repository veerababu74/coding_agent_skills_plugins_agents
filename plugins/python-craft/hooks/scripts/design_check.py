#!/usr/bin/env python3
"""Design checker: flags SOLID and maintainability problems in Python classes and functions.

Linters check style; this checks *design*. Each finding names the principle it
breaks and the refactoring that fixes it, so an AI agent (or a person) can act
on it immediately.

Usage::

    python design_check.py src/              # exit code 1 if anything is found
    python design_check.py app.py --format github

Rules (all thresholds configurable in ``[tool.pycraft.design]`` of pyproject.toml):

==========  ==============================================================
PCD101      Function too long (SRP)
PCD102      Too many parameters (SRP; use a parameter object)
PCD103      Positional boolean flag parameter (SRP; function does two things)
PCD201      Class too long (SRP)
PCD202      Too many public methods (SRP / ISP)
PCD301      Growing if/elif or match on a kind/type (OCP; use Strategy + registry)
PCD401      Subclass refuses an inherited method with NotImplementedError (LSP)
PCD501      Business logic or a constructor creates its own infrastructure (DIP)
PCD502      Core logic reads env vars or the clock directly (DIP)
PCD503      Domain layer imports a framework or I/O library (layering)
PCD601      ``global`` statement: hidden mutable state
PCD602      Singleton: inject one shared instance instead
PCD701      Vague name (Manager/Helper/Utils, ``process``/``handle``...)
PCD702      Grab-bag module (utils.py, helpers.py, misc.py, common.py)
==========  ==============================================================

Silence one finding on its line with ``# design: ignore[PCD301] <reason>``.
Stdlib only; Python 3.11+.
"""

# CLI output goes to stdout by design.
# ruff: noqa: T201, RUF100

from __future__ import annotations

import argparse
import ast
import re
import sys
import tomllib
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field, fields, replace
from pathlib import Path
from typing import Any, Protocol

# ------------------------------------------------------------------ configuration


@dataclass(frozen=True)
class DesignConfig:
    """Thresholds and layer conventions; override in ``[tool.pycraft.design]``."""

    max_function_lines: int = 30
    max_params: int = 5
    max_class_lines: int = 200
    max_public_methods: int = 10
    min_switch_branches: int = 3
    # Directories whose code is business logic: no hidden I/O, env or clock access.
    core_dirs: tuple[str, ...] = ("domain", "application", "services", "use_cases", "usecases")
    # Directories that must stay framework-free.
    domain_dirs: tuple[str, ...] = ("domain",)
    # Files allowed to construct infrastructure (composition roots and entry points).
    composition_roots: tuple[str, ...] = (
        "bootstrap.py", "main.py", "__main__.py", "app.py", "config.py", "settings.py",
        "wsgi.py", "asgi.py", "manage.py", "conftest.py", "container.py", "cli.py",
    )  # fmt: skip
    exclude_dirs: tuple[str, ...] = (
        ".venv", "venv", ".git", "node_modules", "build", "dist", "__pycache__",
        "migrations", "tests", "test", ".tox", ".mypy_cache", ".ruff_cache",
        ".claude", ".codex", ".cursor", ".agents",
    )  # fmt: skip
    disable: tuple[str, ...] = ()

    @classmethod
    def from_mapping(cls, values: dict[str, Any]) -> DesignConfig:
        """Build a config from a TOML table, ignoring unknown keys."""
        known = {f.name: f for f in fields(cls)}
        updates: dict[str, Any] = {}
        for key, value in values.items():
            name = key.replace("-", "_")
            if name in known:
                updates[name] = tuple(value) if isinstance(value, list) else value
        return replace(cls(), **updates)


def find_project_root(start: Path) -> Path | None:
    """Nearest directory at or above ``start`` that contains a pyproject.toml."""
    directory = (start if start.is_dir() else start.parent).resolve()
    for candidate in (directory, *directory.parents):
        if (candidate / "pyproject.toml").is_file():
            return candidate
    return None


def load_config(start: Path, section: str = "design") -> DesignConfig:
    """Read ``[tool.pycraft.<section>]`` from the nearest pyproject.toml above ``start``."""
    root = find_project_root(start)
    if root is None:
        return DesignConfig()
    try:
        data = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError):
        return DesignConfig()
    return DesignConfig.from_mapping(data.get("tool", {}).get("pycraft", {}).get(section, {}))


def layer_parts(path: Path) -> set[str]:
    """Directory names of ``path`` relative to its project root (or as given)."""
    root = find_project_root(path) if path.exists() else None
    try:
        relative = path.resolve().relative_to(root) if root else path
    except ValueError:
        relative = path
    return set(relative.parts[:-1])


# ------------------------------------------------------------------ findings


@dataclass(frozen=True, order=True)
class Finding:
    """One design problem at a source location."""

    path: str
    line: int
    column: int
    code: str
    message: str
    fix: str

    def as_text(self) -> str:
        """``path:line:col CODE message -> fix`` (one line, editor-clickable)."""
        return f"{self.path}:{self.line}:{self.column} {self.code} {self.message} -> {self.fix}"

    def as_github(self) -> str:
        """GitHub Actions annotation."""
        return (
            f"::warning file={self.path},line={self.line},col={self.column},"
            f"title={self.code}::{self.message} -> {self.fix}"
        )


# ------------------------------------------------------------------ rule data

INFRA_CALLS = frozenset({
    "requests.get", "requests.post", "requests.put", "requests.patch", "requests.delete",
    "requests.request", "requests.Session", "httpx.Client", "httpx.AsyncClient", "httpx.get",
    "httpx.post", "create_engine", "sqlalchemy.create_engine", "sessionmaker",
    "psycopg.connect", "psycopg2.connect", "sqlite3.connect", "pymysql.connect",
    "asyncpg.connect", "asyncpg.create_pool", "pymongo.MongoClient", "MongoClient",
    "redis.Redis", "redis.from_url", "boto3.client", "boto3.resource", "boto3.Session",
    "smtplib.SMTP", "smtplib.SMTP_SSL", "urllib.request.urlopen", "urlopen",
    "aiohttp.ClientSession", "socket.socket", "subprocess.run", "subprocess.Popen",
    "subprocess.check_output", "os.system",
})  # fmt: skip
CORE_ONLY_CALLS = frozenset({"open"})  # fine in adapters, a smell in business logic
CLOCK_CALLS = frozenset({
    "datetime.now", "datetime.utcnow", "datetime.today", "date.today", "time.time",
    "datetime.datetime.now", "datetime.datetime.utcnow", "datetime.date.today",
})  # fmt: skip
ENV_CALLS = frozenset({"os.getenv", "os.environ.get", "getenv"})
FRAMEWORK_MODULES = frozenset({
    "fastapi", "starlette", "flask", "django", "rest_framework", "sqlalchemy", "requests",
    "httpx", "aiohttp", "boto3", "botocore", "pydantic", "celery", "redis", "psycopg",
    "psycopg2", "pymongo", "asyncpg",
})  # fmt: skip
NEUTRAL_BASES = frozenset({
    "object", "ABC", "Protocol", "Generic", "NamedTuple", "TypedDict", "Enum", "StrEnum",
    "IntEnum", "Flag", "Exception", "BaseException",
})  # fmt: skip
VAGUE_CLASS_SUFFIXES = ("Manager", "Helper", "Helpers", "Utils", "Util", "Misc", "Stuff")
VAGUE_FUNCTION_NAMES = frozenset({
    "process", "handle", "do", "manage", "do_stuff", "do_it", "process_data", "handle_data",
    "helper", "misc", "run_all", "doit",
})  # fmt: skip
GRAB_BAG_MODULES = frozenset({
    "utils.py", "util.py", "helpers.py", "helper.py", "misc.py", "common.py", "stuff.py",
})  # fmt: skip


def ignore_pattern(marker: str) -> re.Pattern[str]:
    """Build the per-line opt-out regex, e.g. ``# design: ignore[PCD101]``."""
    return re.compile(rf"#\s*{re.escape(marker)}:\s*ignore(?:\[(?P<codes>[A-Z0-9, ]+)\])?")


# ------------------------------------------------------------------ helpers


def dotted_name(node: ast.AST) -> str:
    """``a.b.c`` for Name/Attribute chains, ``""`` for anything else."""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        prefix = dotted_name(node.value)
        return f"{prefix}.{node.attr}" if prefix else ""
    return ""


def body_without_docstring(body: list[ast.stmt]) -> list[ast.stmt]:
    """Statements after a leading docstring."""
    first = body[0] if body else None
    is_docstring = (
        isinstance(first, ast.Expr)
        and isinstance(first.value, ast.Constant)
        and isinstance(first.value.value, str)
    )
    return body[1:] if is_docstring else body


def span(nodes: list[ast.stmt]) -> int:
    """Number of source lines covered by ``nodes``."""
    if not nodes:
        return 0
    return (nodes[-1].end_lineno or nodes[-1].lineno) - nodes[0].lineno + 1


def _switch_subject(test: ast.expr) -> str | None:
    """Return what an ``if`` test dispatches on: ``x == "lit"`` or ``isinstance(x, T)``."""
    if (
        isinstance(test, ast.Compare)
        and len(test.ops) == 1
        and isinstance(test.ops[0], ast.Eq | ast.Is)
        and isinstance(test.comparators[0], ast.Constant)
        and isinstance(test.comparators[0].value, str | int)
        and not isinstance(test.comparators[0].value, bool)
    ):
        return ast.dump(test.left)
    if isinstance(test, ast.Call) and dotted_name(test.func) == "isinstance" and test.args:
        return "isinstance:" + ast.dump(test.args[0])
    return None


def if_chain(node: ast.If) -> list[ast.If]:
    """The ``if``/``elif`` nodes of a chain starting at ``node``."""
    chain = [node]
    while len(chain[-1].orelse) == 1 and isinstance(chain[-1].orelse[0], ast.If):
        chain.append(chain[-1].orelse[0])
    return chain


# ------------------------------------------------------------------ rule framework
#
# Each rule is a small class (Strategy) listed in RULES (Registry). To add a rule:
# write a class with ``node_types`` and ``check()``, add it to RULES, add a test.


@dataclass
class Scope:
    """Where the walker currently is: enclosing functions and class nesting depth."""

    functions: list[str] = field(default_factory=list)
    class_depth: int = 0

    @property
    def is_module_level(self) -> bool:
        """True outside any function or class."""
        return not self.functions and not self.class_depth

    @property
    def in_constructor(self) -> bool:
        """True directly inside an ``__init__`` method."""
        return bool(self.functions) and self.functions[-1] == "__init__"


class ModuleContext:
    """Facts about the module under analysis, plus the findings collected so far."""

    def __init__(
        self, path: Path, source: str, config: DesignConfig, ignore_marker: str = "design"
    ) -> None:
        """Derive layer membership from the path relative to the project root."""
        self.path = path
        self._ignore = ignore_pattern(ignore_marker)
        self.config = config
        self.findings: list[Finding] = []
        self._lines = source.splitlines()
        parts = layer_parts(path)
        self.is_core = bool(parts & set(config.core_dirs))
        self.is_domain = bool(parts & set(config.domain_dirs))
        self.is_composition_root = path.name in config.composition_roots

    def report(self, node: ast.AST, code: str, message: str, fix: str) -> None:
        """Record a finding unless the rule is disabled or the line opts out."""
        line = getattr(node, "lineno", 1)
        if code in self.config.disable or self._is_ignored(line, code):
            return
        column = getattr(node, "col_offset", 0) + 1
        self.findings.append(Finding(str(self.path), line, column, code, message, fix))

    def _is_ignored(self, line: int, code: str) -> bool:
        text = self._lines[line - 1] if 0 < line <= len(self._lines) else ""
        match = self._ignore.search(text)
        if not match:
            return False
        codes = match.group("codes")
        return codes is None or code in {c.strip() for c in codes.split(",")}


class Rule(Protocol):
    """A design rule: inspects nodes of ``node_types`` and reports via the context."""

    node_types: tuple[type[ast.AST], ...]

    def check(self, node: Any, scope: Scope, ctx: ModuleContext) -> None:  # noqa: ANN401 - each rule narrows to its node_types
        """Inspect ``node``; call ``ctx.report`` for each problem."""
        ...


FunctionNode = ast.FunctionDef | ast.AsyncFunctionDef
FUNCTION_TYPES: tuple[type[ast.AST], ...] = (ast.FunctionDef, ast.AsyncFunctionDef)


# ------------------------------------------------------------------ SRP rules


class FunctionLengthRule:
    """PCD101: long functions do several things."""

    node_types = FUNCTION_TYPES

    def check(self, node: FunctionNode, scope: Scope, ctx: ModuleContext) -> None:  # noqa: ARG002
        """Count body lines, excluding the docstring."""
        lines = span(body_without_docstring(node.body))
        limit = ctx.config.max_function_lines
        if lines > limit:
            ctx.report(
                node,
                "PCD101",
                f"function `{node.name}` is {lines} lines (max {limit})",
                "extract well-named helper functions, one per step",
            )


class ParameterRule:
    """PCD102 too many parameters; PCD103 positional boolean flags."""

    node_types = FUNCTION_TYPES

    def check(self, node: FunctionNode, scope: Scope, ctx: ModuleContext) -> None:  # noqa: ARG002
        """Check the parameter count and flag parameters."""
        positional = [*node.args.posonlyargs, *node.args.args]
        if positional and positional[0].arg in {"self", "cls"}:
            positional = positional[1:]
        count = len(positional) + len(node.args.kwonlyargs)
        if count > ctx.config.max_params:
            ctx.report(
                node,
                "PCD102",
                f"`{node.name}` takes {count} parameters (max {ctx.config.max_params})",
                "group related parameters into a frozen dataclass (parameter object), "
                "or split the function",
            )
        if node.name.startswith("_"):
            return
        for arg in positional:
            if isinstance(arg.annotation, ast.Name) and arg.annotation.id == "bool":
                ctx.report(
                    arg,
                    "PCD103",
                    f"boolean flag parameter `{arg.arg}` in `{node.name}`",
                    "a flag means two behaviours: split into two functions, or at least make "
                    f"it keyword-only (`*, {arg.arg}: bool`)",
                )


class ClassSizeRule:
    """PCD201 long classes; PCD202 too many public methods."""

    node_types: tuple[type[ast.AST], ...] = (ast.ClassDef,)

    def check(self, node: ast.ClassDef, scope: Scope, ctx: ModuleContext) -> None:  # noqa: ARG002
        """Measure the class body and its public interface."""
        lines = span(node.body)
        if lines > ctx.config.max_class_lines:
            ctx.report(
                node,
                "PCD201",
                f"class `{node.name}` is {lines} lines (max {ctx.config.max_class_lines})",
                "split it by responsibility into collaborators; keep this class as the "
                "orchestrator",
            )
        public = [n for n in node.body if isinstance(n, FUNCTION_TYPES) and _is_public(n)]
        if len(public) > ctx.config.max_public_methods:
            ctx.report(
                node,
                "PCD202",
                f"class `{node.name}` has {len(public)} public methods "
                f"(max {ctx.config.max_public_methods})",
                "it likely serves several clients: split into role-based classes/Protocols",
            )


def _is_public(node: ast.AST) -> bool:
    return not getattr(node, "name", "_").startswith("_")


# ------------------------------------------------------------------ OCP rule


class ConditionalDispatchRule:
    """PCD301: if/elif or match on a kind/type that grows with every new variant."""

    node_types: tuple[type[ast.AST], ...] = (ast.If, ast.Match)

    def __init__(self) -> None:
        """Track ``elif`` nodes already counted as part of a chain."""
        self._chained: set[int] = set()

    def check(self, node: ast.If | ast.Match, scope: Scope, ctx: ModuleContext) -> None:  # noqa: ARG002
        """Count same-subject branches."""
        branches = (
            self._match_branches(node) if isinstance(node, ast.Match) else self._if_branches(node)
        )
        if branches >= ctx.config.min_switch_branches:
            ctx.report(
                node,
                "PCD301",
                f"conditional dispatch on a kind/type with {branches} branches grows with "
                "every new variant",
                "use Strategy + a registry dict (new variant = new class + one registry line); "
                "a `match` over an Enum you own is fine to keep",
            )

    def _if_branches(self, node: ast.If) -> int:
        if id(node) in self._chained:
            return 0
        chain = if_chain(node)
        self._chained.update(id(n) for n in chain[1:])
        subjects = [_switch_subject(n.test) for n in chain]
        if subjects[0] is None:
            return 0
        return sum(1 for subject in subjects if subject == subjects[0])

    @staticmethod
    def _match_branches(node: ast.Match) -> int:
        return sum(1 for case in node.cases if _is_literal_or_class_pattern(case.pattern))


def _is_literal_or_class_pattern(pattern: ast.pattern) -> bool:
    if isinstance(pattern, ast.MatchClass):
        return True
    return (
        isinstance(pattern, ast.MatchValue)
        and isinstance(pattern.value, ast.Constant)
        and isinstance(pattern.value.value, str)
    )


# ------------------------------------------------------------------ LSP rule


class RefusedBequestRule:
    """PCD401: a subclass that refuses inherited behaviour breaks substitutability."""

    node_types: tuple[type[ast.AST], ...] = (ast.ClassDef,)

    def check(self, node: ast.ClassDef, scope: Scope, ctx: ModuleContext) -> None:  # noqa: ARG002
        """Find non-abstract methods whose whole body raises NotImplementedError."""
        if not _inherits_behaviour(node):
            return
        for method in node.body:
            if isinstance(method, FUNCTION_TYPES) and _only_raises_not_implemented(method):
                ctx.report(
                    method,
                    "PCD401",
                    f"`{node.name}.{getattr(method, 'name', '?')}` refuses an inherited method",
                    "subtypes must honour the base contract: split the base into smaller "
                    "Protocols and implement only the ones this class supports",
                )


def _inherits_behaviour(node: ast.ClassDef) -> bool:
    bases = [dotted_name(b).split(".")[-1] for b in node.bases]
    return any(
        b and b not in NEUTRAL_BASES and not b.endswith(("Error", "Exception")) for b in bases
    )


def _only_raises_not_implemented(method: ast.AST) -> bool:
    decorators = {dotted_name(d).split(".")[-1] for d in getattr(method, "decorator_list", [])}
    body = body_without_docstring(getattr(method, "body", []))
    if "abstractmethod" in decorators or len(body) != 1 or not isinstance(body[0], ast.Raise):
        return False
    raised = body[0].exc
    if isinstance(raised, ast.Call):
        raised = raised.func
    return raised is not None and dotted_name(raised) == "NotImplementedError"


# ------------------------------------------------------------------ DIP / layering rules


class HiddenDependencyRule:
    """PCD501: business logic or constructors that build their own infrastructure."""

    node_types: tuple[type[ast.AST], ...] = (ast.Call,)

    def check(self, node: ast.Call, scope: Scope, ctx: ModuleContext) -> None:
        """Flag infrastructure construction outside adapters and composition roots."""
        name = dotted_name(node.func)
        is_infra = name in INFRA_CALLS or (ctx.is_core and name in CORE_ONLY_CALLS)
        if not is_infra:
            return
        if ctx.is_core:
            where = "business logic"
        elif scope.in_constructor and not ctx.is_composition_root:
            where = "a constructor"
        else:
            return
        ctx.report(
            node,
            "PCD501",
            f"{where} creates its own dependency `{name}(...)`",
            "depend on a Protocol and receive the implementation via __init__; construct "
            "it in the composition root (bootstrap.py)",
        )


class AmbientStateRule:
    """PCD502: core logic reading the clock or environment directly."""

    node_types: tuple[type[ast.AST], ...] = (ast.Call, ast.Subscript)

    def check(self, node: ast.Call | ast.Subscript, scope: Scope, ctx: ModuleContext) -> None:  # noqa: ARG002
        """Flag clock/env reads in core layers."""
        if not ctx.is_core:
            return
        if isinstance(node, ast.Subscript):
            if dotted_name(node.value) == "os.environ":
                ctx.report(
                    node,
                    "PCD502",
                    "core logic reads `os.environ` directly",
                    "read configuration once into a typed settings object and inject the values",
                )
            return
        name = dotted_name(node.func)
        if name in CLOCK_CALLS or name in ENV_CALLS:
            ctx.report(
                node,
                "PCD502",
                f"core logic calls `{name}()` directly",
                "inject a Clock / settings object so behaviour is explicit and testable",
            )


class DomainImportRule:
    """PCD503: the domain layer must not depend on frameworks or I/O libraries."""

    node_types: tuple[type[ast.AST], ...] = (ast.Import, ast.ImportFrom)

    def check(self, node: ast.Import | ast.ImportFrom, scope: Scope, ctx: ModuleContext) -> None:  # noqa: ARG002
        """Flag framework imports in domain modules."""
        if not ctx.is_domain:
            return
        if isinstance(node, ast.Import):
            modules = [alias.name for alias in node.names]
        else:
            modules = [node.module] if node.module and node.level == 0 else []
        for module in modules:
            if module.split(".")[0] in FRAMEWORK_MODULES:
                ctx.report(
                    node,
                    "PCD503",
                    f"domain layer imports `{module}`",
                    "keep the domain framework-free; move this to infrastructure/interfaces "
                    "behind a Protocol in domain/ports.py",
                )


# ------------------------------------------------------------------ state and naming rules


class GlobalStateRule:
    """PCD601: ``global`` statements hide mutable state."""

    node_types: tuple[type[ast.AST], ...] = (ast.Global,)

    def check(self, node: ast.Global, scope: Scope, ctx: ModuleContext) -> None:  # noqa: ARG002
        """Flag every ``global`` statement."""
        ctx.report(
            node,
            "PCD601",
            f"`global {', '.join(node.names)}` hides mutable state",
            "hold the state in an object created in the composition root and inject it",
        )


class SingletonRule:
    """PCD602: Singletons are hidden globals; inject a shared instance instead."""

    node_types: tuple[type[ast.AST], ...] = (ast.ClassDef,)

    def check(self, node: ast.ClassDef, scope: Scope, ctx: ModuleContext) -> None:  # noqa: ARG002
        """Look for instance-caching class attributes."""
        names = {
            target.id
            for stmt in node.body
            if isinstance(stmt, ast.Assign | ast.AnnAssign)
            for target in (stmt.targets if isinstance(stmt, ast.Assign) else [stmt.target])
            if isinstance(target, ast.Name)
        }
        if names & {"_instance", "_instances", "__instance"}:
            ctx.report(
                node,
                "PCD602",
                f"`{node.name}` is a Singleton (hidden global state, hard to test)",
                "create one instance in the composition root and inject it where needed",
            )


class VagueNameRule:
    """PCD701: names that hide the responsibility (Manager, Helper, process...)."""

    node_types: tuple[type[ast.AST], ...] = (ast.ClassDef, *FUNCTION_TYPES)

    def check(self, node: ast.ClassDef | FunctionNode, scope: Scope, ctx: ModuleContext) -> None:
        """Flag vague class names anywhere and vague module-level function names."""
        if isinstance(node, ast.ClassDef):
            if node.name.endswith(VAGUE_CLASS_SUFFIXES):
                ctx.report(
                    node,
                    "PCD701",
                    f"vague class name `{node.name}`",
                    "name it after its single responsibility (e.g. InvoiceRenderer, "
                    "PaymentRetrier)",
                )
        elif scope.is_module_level and node.name in VAGUE_FUNCTION_NAMES:
            ctx.report(
                node,
                "PCD701",
                f"vague function name `{node.name}`",
                "name the outcome: e.g. `calculate_invoice_total`, `send_welcome_email`",
            )


class GrabBagModuleRule:
    """PCD702: utils/helpers modules collect unrelated code."""

    node_types: tuple[type[ast.AST], ...] = (ast.Module,)

    def check(self, node: ast.Module, scope: Scope, ctx: ModuleContext) -> None:  # noqa: ARG002
        """Flag the module by file name."""
        if ctx.path.name in GRAB_BAG_MODULES:
            ctx.report(
                node.body[0] if node.body else node,
                "PCD702",
                f"grab-bag module `{ctx.path.name}` collects unrelated functions",
                "move each function next to its caller or into a module named after its purpose",
            )


# Registry: the single list of active rules.
RULES: tuple[type[Rule], ...] = (
    FunctionLengthRule,
    ParameterRule,
    ClassSizeRule,
    ConditionalDispatchRule,
    RefusedBequestRule,
    HiddenDependencyRule,
    AmbientStateRule,
    DomainImportRule,
    GlobalStateRule,
    SingletonRule,
    VagueNameRule,
    GrabBagModuleRule,
)


# ------------------------------------------------------------------ walker


class RuleWalker:
    """Walks a syntax tree once, tracking scope, and hands each node to its rules."""

    def __init__(self, rules: Iterable[Rule]) -> None:
        """Index rules by the node types they inspect."""
        self._by_type: dict[type[ast.AST], list[Rule]] = {}
        for rule in rules:
            for node_type in rule.node_types:
                self._by_type.setdefault(node_type, []).append(rule)

    def walk(self, tree: ast.Module, ctx: ModuleContext) -> None:
        """Apply every rule to every matching node of ``tree``."""
        self._visit(tree, Scope(), ctx)

    def _visit(self, node: ast.AST, scope: Scope, ctx: ModuleContext) -> None:
        for rule in self._by_type.get(type(node), ()):
            rule.check(node, scope, ctx)
        if isinstance(node, ast.ClassDef):
            scope.class_depth += 1
        elif isinstance(node, FUNCTION_TYPES):
            scope.functions.append(getattr(node, "name", ""))
        for child in ast.iter_child_nodes(node):
            self._visit(child, scope, ctx)
        if isinstance(node, ast.ClassDef):
            scope.class_depth -= 1
        elif isinstance(node, FUNCTION_TYPES):
            scope.functions.pop()


# ------------------------------------------------------------------ public API


def check_source(source: str, path: Path, config: DesignConfig | None = None) -> list[Finding]:
    """Analyse one module's source text."""
    try:
        tree = ast.parse(source, filename=str(path))
    except SyntaxError:
        return []  # syntax errors are the linter's job
    ctx = ModuleContext(path, source, config or DesignConfig())
    RuleWalker(rule() for rule in RULES).walk(tree, ctx)
    return sorted(ctx.findings)


def iter_python_files(paths: Iterable[Path], config: DesignConfig) -> Iterator[Path]:
    """Yield .py files under ``paths``, skipping excluded directories."""
    for path in paths:
        if path.is_file() and path.suffix == ".py":
            yield path
        elif path.is_dir():
            for file in sorted(path.rglob("*.py")):
                relative = file.relative_to(path).parts[:-1]
                if not set(relative) & set(config.exclude_dirs):
                    yield file


def check_paths(paths: Iterable[Path], config: DesignConfig | None = None) -> list[Finding]:
    """Analyse files and directories."""
    paths = list(paths)
    resolved = config or load_config(paths[0] if paths else Path.cwd())
    findings: list[Finding] = []
    for file in iter_python_files(paths, resolved):
        try:
            source = file.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        findings += check_source(source, file, resolved)
    return findings


def main(argv: list[str] | None = None) -> int:
    """CLI entry point; returns 1 when findings exist."""
    parser = argparse.ArgumentParser(description="Check Python code for SOLID/design problems.")
    parser.add_argument("paths", nargs="*", type=Path, default=[Path()])
    parser.add_argument("--format", choices=("text", "github"), default="text")
    args = parser.parse_args(argv)
    findings = check_paths(args.paths)
    for finding in findings:
        print(finding.as_github() if args.format == "github" else finding.as_text())
    if findings:
        print(f"\n{len(findings)} design issue(s). See the python-production-code skill, "
              "references/class-function-design.md, for each fix.", file=sys.stderr)  # fmt: skip
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())

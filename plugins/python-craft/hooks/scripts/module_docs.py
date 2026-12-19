#!/usr/bin/env python3
"""Module documentation: generate per-package pages and check they stay complete and current.

Every package gets a page in ``docs/modules/<package>.md`` that explains what is
inside it (classes, methods, functions), how it works, how it connects to the
rest of the project, with examples and Mermaid diagrams. The application gets
``docs/architecture.md`` with its components and one sequence diagram per
scenario.

Usage::

    python module_docs.py outline [project]   # create missing pages, refresh generated parts
    python module_docs.py check [paths...]    # exit code 1 if docs are missing or stale

``outline`` writes the parts that can be derived from code between
``<!-- pycraft:begin NAME -->`` / ``<!-- pycraft:end NAME -->`` markers: the
module list, the public API tables, a class diagram (inheritance, Protocol
implementations, constructor dependencies) and the package-dependency graph.
It never touches text outside those markers, so re-running it after a code
change keeps the reference current while the hand-written explanation stays.

==========  ==============================================================
PDC101      Package has no documentation page
PDC102      Public class, function or method is not mentioned on its page
PDC103      Page has no hand-written flow diagram (flowchart/sequence/state)
PDC104      Mermaid block is malformed (unknown diagram type, unclosed block)
PDC105      Python example on the page does not parse
PDC106      Page documents a symbol that no longer exists
PDC107      Page is missing a required section
PDC108      Project has several packages but no architecture page
PDC109      ``TODO(docs)`` placeholder left on the page
PDC110      Generated section is out of date (run ``module_docs.py outline``)
==========  ==============================================================

Silence a code for one page with ``<!-- docs: ignore[PDC102] reason -->``.
Configure in ``[tool.pycraft.docs]``: ``enabled``, ``docs-dir``,
``architecture-page``, ``required-sections``, ``architecture-sections``,
``exclude-dirs``, ``disable``. Stdlib only; Python 3.11+.
"""

# CLI output goes to stdout by design.
# ruff: noqa: T201, RUF100

from __future__ import annotations

import argparse
import ast
import os
import re
import sys
import tomllib
from collections import defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field, fields, replace
from pathlib import Path
from typing import Any

from design_check import DesignConfig, Finding, dotted_name, find_project_root

SECTION = "docs"
PLACEHOLDER = "TODO(docs)"
GENERATED_NOTE = (
    "<!-- Sections between pycraft:begin/end markers are generated from the code: "
    "refresh them with `module_docs.py outline`. Edit everything else by hand. -->"
)
BLOCK = re.compile(
    r"<!-- pycraft:begin (?P<name>[\w-]+) -->\n(?P<body>.*?)<!-- pycraft:end (?P=name) -->",
    re.DOTALL,
)
FENCE = re.compile(r"^```(?P<lang>[\w-]*)[^\n]*\n(?P<body>.*?)^```\s*$", re.DOTALL | re.MULTILINE)
IGNORE = re.compile(r"<!--\s*docs:\s*ignore\[(?P<codes>[A-Z0-9, ]+)\]")
H2 = re.compile(r"^##\s+(?P<title>.+?)\s*$", re.MULTILINE)
H3_SYMBOL = re.compile(r"^###\s+`(?P<name>[A-Za-z_]\w*)`", re.MULTILINE)
DIAGRAM_TYPES = frozenset({
    "flowchart", "graph", "sequenceDiagram", "classDiagram", "stateDiagram",
    "stateDiagram-v2", "erDiagram", "journey", "gantt", "pie", "mindmap", "timeline",
    "gitGraph", "quadrantChart", "requirementDiagram", "C4Context", "C4Container",
    "C4Component", "C4Dynamic", "sankey-beta", "xychart-beta", "block-beta",
    "packet-beta", "architecture-beta", "kanban",
})  # fmt: skip
FLOW_TYPES = frozenset({"flowchart", "graph", "sequenceDiagram", "stateDiagram", "stateDiagram-v2"})
# Keywords that open a block closed by ``end`` (sequence and flowchart diagrams).
BLOCK_OPENERS = frozenset(
    {"alt", "opt", "loop", "par", "critical", "break", "rect", "subgraph", "box"}
)
# A flowchart node label with unquoted parentheses: A[call foo()] (write A["call foo()"]).
UNQUOTED_PARENS = re.compile(r"\w\[(?![(\"/\\\[])[^\]\"\n]*[()][^\]\n]*\]")
# Mermaid keywords that break a flowchart when used as a node id.
RESERVED_NODE = re.compile(r"^\s*(?:call|click)\s*(?:[\[({]|--|==|-\.)", re.MULTILINE)
MIN_PACKAGES_FOR_ARCHITECTURE = 2
ENUM_BASES = frozenset({"Enum", "StrEnum", "IntEnum", "Flag", "IntFlag"})
RECORD_BASES = frozenset({"BaseModel", "NamedTuple", "TypedDict", "BaseSettings", "Schema"})
KIND_LABEL = {
    "protocol": "Protocol (port)",
    "dataclass": "dataclass",
    "record": "data model",
    "enum": "enum",
    "exception": "exception",
    "class": "class",
}
STEREOTYPE = {"protocol": "interface", "enum": "enumeration", "exception": "exception"}


# ------------------------------------------------------------------ config


@dataclass(frozen=True)
class DocsConfig:
    """Where pages live and what they must contain; override in ``[tool.pycraft.docs]``."""

    enabled: bool = True
    docs_dir: str = "docs/modules"
    architecture_page: str = "docs/architecture.md"
    required_sections: tuple[str, ...] = (
        "Overview", "Public API", "How it works", "Connections", "Examples",
    )  # fmt: skip
    architecture_sections: tuple[str, ...] = ("Overview", "Components", "Scenarios")
    exclude_dirs: tuple[str, ...] = (*DesignConfig.exclude_dirs, "examples", "docs", "scripts")
    disable: tuple[str, ...] = ()

    @classmethod
    def from_mapping(cls, values: dict[str, Any]) -> DocsConfig:
        """Build a config from a TOML table, ignoring unknown keys."""
        known = {f.name for f in fields(cls)}
        updates = {
            key.replace("-", "_"): tuple(value) if isinstance(value, list) else value
            for key, value in values.items()
            if key.replace("-", "_") in known
        }
        return replace(cls(), **updates)  # type: ignore[arg-type]  # TOML values are untyped


def load_docs_config(start: Path) -> DocsConfig:
    """Read ``[tool.pycraft.docs]`` from the nearest pyproject.toml above ``start``."""
    root = find_project_root(start)
    if root is None:
        return DocsConfig()
    try:
        data = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError):
        return DocsConfig()
    return DocsConfig.from_mapping(data.get("tool", {}).get("pycraft", {}).get(SECTION, {}))


# ------------------------------------------------------------------ code model


@dataclass(frozen=True)
class Member:
    """A public method or property of a class."""

    name: str
    signature: str
    summary: str
    kind: str  # method, async method, property, classmethod, staticmethod
    params: tuple[str, ...]
    returns: str


@dataclass(frozen=True)
class Symbol:
    """A public top-level class or function."""

    name: str
    kind: str  # function, async function, class, dataclass, record, protocol, enum, exception
    module: str
    signature: str
    summary: str
    bases: tuple[str, ...] = ()
    members: tuple[Member, ...] = ()
    fields: tuple[tuple[str, str], ...] = ()  # (name, annotation) for records and enums
    uses: tuple[tuple[str, tuple[str, ...]], ...] = ()  # (attribute, type names it mentions)
    attributes: frozenset[str] = frozenset()  # every attribute and method name instances have

    @property
    def is_class(self) -> bool:
        """Classes have a box in the class diagram; functions don't."""
        return "function" not in self.kind


@dataclass(frozen=True)
class Module:
    """One ``.py`` file of a package."""

    name: str
    path: Path
    summary: str
    symbols: tuple[Symbol, ...]
    imports: frozenset[str]


@dataclass
class Package:
    """A directory with ``__init__.py``; documented by one page."""

    name: str
    path: Path
    modules: list[Module]

    @property
    def symbols(self) -> list[Symbol]:
        """Public symbols of every module, in file order."""
        return [symbol for module in self.modules for symbol in module.symbols]

    @property
    def summary(self) -> str:
        """First docstring line of ``__init__.py``."""
        init = next((m for m in self.modules if m.path.name == "__init__.py"), None)
        return init.summary if init else ""


def first_line(node: ast.AST) -> str:
    """First line of a docstring, or ``""``."""
    if isinstance(node, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
        docstring = ast.get_docstring(node)
        return docstring.strip().splitlines()[0].strip() if docstring else ""
    return ""


def short(text: str, limit: int = 30) -> str:
    """Shorten long default values so tables stay readable."""
    return text if len(text) <= limit else text[: limit - 1] + "…"


def render_arg(arg: ast.arg, default: ast.expr | None) -> str:
    """``name: annotation = default``."""
    text = arg.arg
    if arg.annotation is not None:
        text += f": {ast.unparse(arg.annotation)}"
    if default is not None:
        text += f" = {short(ast.unparse(default))}"
    return text


def render_args(args: ast.arguments, *, skip_first: bool) -> list[str]:
    """Parameters as source text, without ``self``/``cls``."""
    positional = [*args.posonlyargs, *args.args]
    defaults: list[ast.expr | None] = [None] * (len(positional) - len(args.defaults))
    defaults += args.defaults
    parts = [render_arg(arg, default) for arg, default in zip(positional, defaults, strict=True)]
    parts = parts[1:] if skip_first and parts else parts
    if args.vararg:
        parts.append("*" + render_arg(args.vararg, None))
    elif args.kwonlyargs:
        parts.append("*")
    parts += [render_arg(a, d) for a, d in zip(args.kwonlyargs, args.kw_defaults, strict=True)]
    if args.kwarg:
        parts.append("**" + render_arg(args.kwarg, None))
    return parts


def param_names(args: ast.arguments, *, skip_first: bool) -> tuple[str, ...]:
    """Parameter names only (for diagrams)."""
    names = [a.arg for a in [*args.posonlyargs, *args.args]]
    names = names[1:] if skip_first and names else names
    return tuple(names + [a.arg for a in args.kwonlyargs])


def signature(node: ast.FunctionDef | ast.AsyncFunctionDef, *, method: bool) -> str:
    """``name(params) -> return``."""
    params = ", ".join(render_args(node.args, skip_first=method and not is_static(node)))
    returns = f" -> {ast.unparse(node.returns)}" if node.returns is not None else ""
    return f"{node.name}({params}){returns}"


def decorator_names(node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef) -> set[str]:
    """Last dotted part of each decorator (``functools.cache`` -> ``cache``)."""
    names = set()
    for decorator in node.decorator_list:
        target = decorator.func if isinstance(decorator, ast.Call) else decorator
        names.add(dotted_name(target).rsplit(".", 1)[-1])
    return names


def is_static(node: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    """Static methods have no ``self``."""
    return "staticmethod" in decorator_names(node)


def member_kind(node: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    """How a method is called."""
    decorators = decorator_names(node)
    for kind in ("property", "cached_property", "classmethod", "staticmethod"):
        if kind in decorators:
            return "property" if kind == "cached_property" else kind
    return "async method" if isinstance(node, ast.AsyncFunctionDef) else "method"


def base_names(node: ast.ClassDef) -> tuple[str, ...]:
    """Base classes by their last dotted part (``Generic[T]`` -> ``Generic``)."""
    names = []
    for base in node.bases:
        target = base.value if isinstance(base, ast.Subscript) else base
        if name := dotted_name(target).rsplit(".", 1)[-1]:
            names.append(name)
    return tuple(names)


def class_kind(node: ast.ClassDef) -> str:
    """Protocol, enum, exception, dataclass, data model or plain class."""
    bases = set(base_names(node))
    if "Protocol" in bases:
        return "protocol"
    if bases & ENUM_BASES:
        return "enum"
    if any(base.endswith(("Error", "Exception")) for base in bases):
        return "exception"
    if "dataclass" in decorator_names(node):
        return "dataclass"
    return "record" if bases & RECORD_BASES else "class"


def type_names(annotation: ast.expr | None) -> tuple[str, ...]:
    """Identifiers an annotation mentions (``list[Chunk] | None`` -> ``list, Chunk, None``)."""
    if annotation is None:
        return ()
    found = []
    for node in ast.walk(annotation):
        if isinstance(node, ast.Name):
            found.append(node.id)
        elif isinstance(node, ast.Attribute):
            found.append(node.attr)
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            found += re.findall(r"[A-Za-z_]\w*", node.value)  # string annotations
    return tuple(dict.fromkeys(found))


def class_fields(node: ast.ClassDef) -> list[tuple[str, str, ast.expr | None, ast.expr]]:
    """Annotated class attributes: (name, annotation, default, annotation node)."""
    result = []
    for statement in node.body:
        if isinstance(statement, ast.AnnAssign) and isinstance(statement.target, ast.Name):
            annotation = ast.unparse(statement.annotation)
            if not annotation.startswith(("ClassVar", "typing.ClassVar")):
                result.append(
                    (statement.target.id, annotation, statement.value, statement.annotation)
                )
    return result


def enum_members(node: ast.ClassDef) -> list[str]:
    """Names assigned in an enum body."""
    names = []
    for statement in node.body:
        if isinstance(statement, ast.Assign):
            names += [t.id for t in statement.targets if isinstance(t, ast.Name)]
    return names


def find_init(node: ast.ClassDef) -> ast.FunctionDef | None:
    """The class's own ``__init__``."""
    for statement in node.body:
        if isinstance(statement, ast.FunctionDef) and statement.name == "__init__":
            return statement
    return None


def attribute_names(node: ast.ClassDef) -> frozenset[str]:
    """Names an instance exposes: class attributes, ``self.x`` in ``__init__``, methods."""
    names: set[str] = set()
    for statement in node.body:
        if isinstance(statement, ast.AnnAssign) and isinstance(statement.target, ast.Name):
            names.add(statement.target.id)
        elif isinstance(statement, ast.Assign):
            names.update(t.id for t in statement.targets if isinstance(t, ast.Name))
        elif isinstance(statement, ast.FunctionDef | ast.AsyncFunctionDef):
            names.add(statement.name)
    if (init := find_init(node)) is not None:
        names.update(
            target.attr
            for target in ast.walk(init)
            if isinstance(target, ast.Attribute)
            and isinstance(target.ctx, ast.Store)
            and dotted_name(target.value) == "self"
        )
    return frozenset(names)


def describe_members(node: ast.ClassDef) -> tuple[Member, ...]:
    """Public methods and properties, in source order."""
    members = []
    for item in node.body:
        if not isinstance(item, ast.FunctionDef | ast.AsyncFunctionDef):
            continue
        if item.name.startswith("_") or any(
            isinstance(d, ast.Attribute) and d.attr in {"setter", "deleter"}
            for d in item.decorator_list
        ):
            continue
        static = is_static(item)
        members.append(Member(
            name=item.name,
            signature=signature(item, method=True),
            summary=first_line(item),
            kind=member_kind(item),
            params=param_names(item.args, skip_first=not static),
            returns=ast.unparse(item.returns) if item.returns is not None else "",
        ))  # fmt: skip
    return tuple(members)


def describe_class(node: ast.ClassDef, module: str) -> Symbol:
    """Model a public class."""
    kind = class_kind(node)
    attributes = class_fields(node)
    uses = [(name, type_names(annotation)) for name, _, _, annotation in attributes]
    record_fields: tuple[tuple[str, str], ...] = ()
    if kind == "enum":
        record_fields = tuple((name, "") for name in enum_members(node))
        constructor = ""
    elif kind in {"dataclass", "record"}:
        record_fields = tuple((name, annotation) for name, annotation, _, _ in attributes)
        params = [
            f"{name}: {annotation}" + (f" = {short(ast.unparse(default))}" if default else "")
            for name, annotation, default, _ in attributes
        ]
        constructor = f"{node.name}({', '.join(params)})"
    elif (init := find_init(node)) is not None:
        constructor = f"{node.name}({', '.join(render_args(init.args, skip_first=True))})"
        uses += [(arg.arg, type_names(arg.annotation)) for arg in init.args.args[1:]]
        uses += [(arg.arg, type_names(arg.annotation)) for arg in init.args.kwonlyargs]
    else:
        constructor = "" if kind == "protocol" else f"{node.name}()"
    return Symbol(
        name=node.name,
        kind=kind,
        module=module,
        signature=constructor,
        summary=first_line(node),
        bases=base_names(node),
        members=describe_members(node),
        fields=record_fields,
        uses=tuple(uses),
        attributes=attribute_names(node),
    )


def describe_function(node: ast.FunctionDef | ast.AsyncFunctionDef, module: str) -> Symbol:
    """Model a public function."""
    kind = "async function" if isinstance(node, ast.AsyncFunctionDef) else "function"
    return Symbol(node.name, kind, module, signature(node, method=False), first_line(node))


def resolve_imports(tree: ast.Module, package: list[str]) -> frozenset[str]:
    """Every dotted name an import may refer to, relative imports resolved."""
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = package[: len(package) - node.level + 1] if node.level else []
            stem = ".".join([*base, *(node.module.split(".") if node.module else [])])
            if stem:
                names.add(stem)
            names.update(f"{stem}.{alias.name}".strip(".") for alias in node.names)
    return frozenset(names)


def parse_module(path: Path, package: str) -> Module | None:
    """Model one file; ``None`` when it can't be read or parsed."""
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except (OSError, UnicodeDecodeError, SyntaxError):
        return None
    symbols: list[Symbol] = []
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and not node.name.startswith("_"):
            symbols.append(describe_class(node, path.name))
        elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and not node.name.startswith(
            "_"
        ):
            symbols.append(describe_function(node, path.name))
    stem = "" if path.name == "__init__.py" else path.stem
    name = f"{package}.{stem}" if stem else package
    imports = resolve_imports(tree, package.split("."))
    return Module(name, path, first_line(tree), tuple(symbols), imports)


# ------------------------------------------------------------------ project


@dataclass
class Project:
    """The packages of one project and how they relate."""

    root: Path
    config: DocsConfig
    packages: dict[str, Package] = field(default_factory=dict)

    @classmethod
    def load(cls, root: Path, config: DocsConfig) -> Project:
        """Discover every package under ``src/`` (or the root) with public code."""
        project = cls(root.resolve(), config)
        base = project.source_root
        for init in sorted(base.rglob("__init__.py")):
            relative = init.parent.relative_to(base)
            if not relative.parts or set(relative.parts) & set(config.exclude_dirs):
                continue
            name = ".".join(relative.parts)
            files = sorted(init.parent.glob("*.py"))
            files = [f for f in files if f.name == "__init__.py" or not f.name.startswith("_")]
            modules = [m for f in files if (m := parse_module(f, name)) is not None]
            if any(m.symbols for m in modules):
                project.packages[name] = Package(name, init.parent, modules)
        return project

    @property
    def source_root(self) -> Path:
        """``src/`` when present, else the project root."""
        src = self.root / "src"
        return src if src.is_dir() else self.root

    def page(self, package: str) -> Path:
        """Where a package's page lives."""
        return self.root / self.config.docs_dir / f"{package}.md"

    @property
    def architecture(self) -> Path:
        """Where the application overview lives."""
        return self.root / self.config.architecture_page

    def owner(self, dotted: str) -> str | None:
        """The documented package a dotted import name belongs to (longest prefix)."""
        parts = dotted.split(".")
        for size in range(len(parts), 0, -1):
            if (candidate := ".".join(parts[:size])) in self.packages:
                return candidate
        return None

    def dependencies(self, package: str) -> list[str]:
        """Other packages that ``package`` imports."""
        imports = {i for m in self.packages[package].modules for i in m.imports}
        owners = {self.owner(name) for name in imports}
        return sorted(o for o in owners if o and o != package)

    def users(self, package: str) -> list[str]:
        """Packages that import ``package``."""
        return sorted(p for p in self.packages if package in self.dependencies(p))

    def third_party(self, package: str) -> list[str]:
        """Top-level names of external libraries ``package`` imports."""
        roots = {name.split(".")[0] for name in self.packages}
        imports = {i.split(".")[0] for m in self.packages[package].modules for i in m.imports}
        external = imports - roots - set(sys.stdlib_module_names) - {"__future__"}
        return sorted(external)

    def classes(self) -> dict[str, Symbol]:
        """Every public class of the project by name."""
        return {s.name: s for p in self.packages.values() for s in p.symbols if s.is_class}

    def packages_for(self, targets: Iterable[Path]) -> set[str]:
        """Packages containing (or contained in) the target files and directories."""
        selected: set[str] = set()
        for target in targets:
            for name, package in self.packages.items():
                inside = target.is_dir() and package.path.is_relative_to(target)
                if inside or (target.is_file() and target.parent == package.path):
                    selected.add(name)
        return selected


# ------------------------------------------------------------------ rendering


def cell(text: str) -> str:
    """Escape a value for a Markdown table cell."""
    return text.replace("|", "\\|").replace("\n", " ") or "—"


def node_id(name: str) -> str:
    """A Mermaid-safe identifier for a dotted name."""
    return re.sub(r"\W", "_", name)


def mermaid_type(annotation: str) -> str:
    """Simplify a type for a class-diagram label (``list[Chunk] | None`` -> ``list~Chunk~``)."""
    text = re.sub(r"\s*\|\s*None\b|\bNone\s*\|\s*", "", annotation).strip()
    if match := re.fullmatch(r"([\w.]+)\[([\w.]+)\]", text):
        return f"{match[1].rsplit('.', 1)[-1]}~{match[2].rsplit('.', 1)[-1]}~"
    match = re.match(r"[\w.]+", text)
    return match[0].rsplit(".", 1)[-1] if match else ""


def render_modules(package: Package) -> str:
    """Table of the package's files."""
    rows = ["| Module | Purpose |", "|---|---|"]
    rows += [f"| `{m.path.name}` | {cell(m.summary)} |" for m in package.modules]
    return "\n".join(rows) + "\n"


def render_class(symbol: Symbol) -> list[str]:
    """API reference for one class."""
    lines = [f"### `{symbol.name}`", "", f"*{KIND_LABEL[symbol.kind]}* in `{symbol.module}`"]
    if symbol.bases:
        lines[-1] += " · bases: " + ", ".join(f"`{b}`" for b in symbol.bases)
    lines += ["", symbol.summary or "—", ""]
    if symbol.signature:
        lines += [f"**Create:** `{symbol.signature}`", ""]
    if symbol.kind == "enum" and symbol.fields:
        lines += ["**Values:** " + ", ".join(f"`{name}`" for name, _ in symbol.fields), ""]
    if symbol.members:
        lines += ["| Member | Kind | Signature | What it does |", "|---|---|---|---|"]
        lines += [
            f"| `{m.name}` | {m.kind} | `{cell(m.signature)}` | {cell(m.summary)} |"
            for m in symbol.members
        ]
        lines.append("")
    return lines


def render_api(package: Package) -> str:
    """Reference for every public class and function."""
    lines: list[str] = []
    for symbol in (s for s in package.symbols if s.is_class):
        lines += render_class(symbol)
    functions = [s for s in package.symbols if not s.is_class]
    if functions:
        lines += ["### Functions", "", "| Function | Module | Signature | What it does |"]
        lines.append("|---|---|---|---|")
        lines += [
            f"| `{f.name}` | `{f.module}` | `{cell(f.signature)}` | {cell(f.summary)} |"
            for f in functions
        ]
        lines.append("")
    return "\n".join(lines)


def class_box(symbol: Symbol) -> list[str]:
    """One class in a Mermaid class diagram."""
    lines = [f"    class {symbol.name} {{"]
    if stereotype := STEREOTYPE.get(symbol.kind) or (
        "dataclass" if symbol.kind == "dataclass" else ""
    ):
        lines.append(f"        <<{stereotype}>>")
    for name, annotation in symbol.fields:
        label = mermaid_type(annotation)
        lines.append(f"        +{name}" + (f": {label}" if label else ""))
    for member in symbol.members:
        returns = mermaid_type(member.returns)
        if member.kind == "property":
            lines.append(f"        +{member.name}" + (f": {returns}" if returns else ""))
        else:
            lines.append(f"        +{member.name}({', '.join(member.params)}) {returns}".rstrip())
    return [*lines, "    }"]


def realizes(port: Symbol, symbol: Symbol) -> bool:
    """``symbol`` structurally implements the Protocol ``port``."""
    if not port.members or port.name == symbol.name or symbol.kind == "protocol":
        return False
    arity = {m.name: len(m.params) for m in symbol.members if m.kind != "property"}
    methods = [m for m in port.members if m.kind != "property"]
    same_methods = all(arity.get(m.name) == len(m.params) for m in methods)
    return same_methods and port.attributes <= symbol.attributes  # properties may be attributes


def class_relations(package: Package, classes: dict[str, Symbol]) -> list[str]:
    """Inheritance, Protocol implementation and constructor dependencies."""
    local = [s for s in package.symbols if s.is_class]
    names = {s.name for s in local}
    ports = [s for s in classes.values() if s.kind == "protocol"]
    edges: set[str] = set()
    for symbol in local:
        edges.update(f"    {base} <|-- {symbol.name}" for base in symbol.bases if base in classes)
        edges.update(f"    {p.name} <|.. {symbol.name}" for p in ports if realizes(p, symbol))
        for attribute, used in symbol.uses:
            edges.update(
                f"    {symbol.name} --> {name} : {attribute}"
                for name in used
                if name in classes and name != symbol.name
            )
    edges.update(
        f"    {p.name} <|.. {s.name}"
        for p in ports
        if p.name in names
        for s in classes.values()
        if s.name not in names and realizes(p, s)
    )
    return sorted(edges)


def render_class_diagram(package: Package, classes: dict[str, Symbol]) -> str:
    """Mermaid class diagram of the package's classes and their neighbours."""
    local = [s for s in package.symbols if s.is_class]
    if not local:
        return "This package has no classes; see the functions below.\n"
    lines = ["```mermaid", "classDiagram", "    direction LR"]
    for symbol in local:
        lines += class_box(symbol)
    lines += class_relations(package, classes)
    return "\n".join([*lines, "```"]) + "\n"


def render_connections(project: Project, package: str) -> str:
    """What the package depends on, what uses it, and the libraries it imports."""
    deps, users = project.dependencies(package), project.users(package)
    libraries = project.third_party(package)
    lines = [
        "**Depends on:** " + (", ".join(f"`{d}`" for d in deps) or "nothing else in this project"),
        "",
        "**Used by:** " + (", ".join(f"`{u}`" for u in users) or "no other package (entry point)"),
        "",
        "**Third-party libraries:** " + (", ".join(f"`{lib}`" for lib in libraries) or "none"),
        "",
    ]
    if deps or users:
        this = node_id(package)
        lines += ["```mermaid", "flowchart LR", f'    {this}["{package}"]:::current']
        lines += [f'    {this} --> {node_id(d)}["{d}"]' for d in deps]
        lines += [f'    {node_id(u)}["{u}"] --> {this}' for u in users]
        lines += ["    classDef current stroke-width:3px", "```", ""]
    return "\n".join(lines)


def render_components(project: Project) -> str:
    """Architecture page: package table and dependency graph."""
    docs_dir = project.root / project.config.docs_dir
    relative = os.path.relpath(docs_dir, project.architecture.parent)
    lines = ["| Package | Purpose | Page |", "|---|---|---|"]
    lines += [
        f"| `{name}` | {cell(p.summary)} | [{name}]({relative}/{name}.md) |"
        for name, p in sorted(project.packages.items())
    ]
    lines += ["", "```mermaid", "flowchart TD"]
    lines += [f'    {node_id(name)}["{name}"]' for name in sorted(project.packages)]
    lines += [
        f"    {node_id(name)} --> {node_id(dep)}"
        for name in sorted(project.packages)
        for dep in project.dependencies(name)
    ]
    return "\n".join([*lines, "```"]) + "\n"


def generated(name: str, body: str) -> str:
    """A refreshable block."""
    return f"<!-- pycraft:begin {name} -->\n{body}<!-- pycraft:end {name} -->"


def generated_blocks(project: Project, package: str) -> dict[str, str]:
    """Fresh bodies of a package page's generated blocks."""
    pkg = project.packages[package]
    return {
        "modules": render_modules(pkg),
        "class-diagram": render_class_diagram(pkg, project.classes()),
        "api": render_api(pkg),
        "connections": render_connections(project, package),
    }


def render_page(project: Project, package: str) -> str:
    """A new package page: generated reference plus sections to write by hand."""
    blocks = generated_blocks(project, package)
    summary = project.packages[package].summary
    return "\n".join([
        f"# `{package}`",
        "",
        GENERATED_NOTE,
        "",
        "## Overview",
        "",
        summary or f"{PLACEHOLDER}: one sentence on what this package is for.",
        "",
        f"{PLACEHOLDER}: who calls it, the problem it solves, and the design idea behind it "
        "(which pattern, which port it implements, why it is split this way).",
        "",
        generated("modules", blocks["modules"]),
        "",
        "## Public API",
        "",
        generated("class-diagram", blocks["class-diagram"]),
        "",
        generated("api", blocks["api"]),
        "",
        "## How it works",
        "",
        f"{PLACEHOLDER}: walk through the main flow in a few sentences, then draw it.",
        "",
        "```mermaid",
        "flowchart TD",
        '    start(["TODO(docs) entry point"]) --> step["TODO(docs) main step"]',
        '    step --> done(["TODO(docs) result"])',
        "```",
        "",
        "### Scenarios",
        "",
        f"{PLACEHOLDER}: one sequence diagram per scenario: happy path, invalid input, "
        "a dependency failing, retry or fallback, empty result.",
        "",
        "```mermaid",
        "sequenceDiagram",
        "    participant Caller",
        "    participant Package as TODO(docs)",
        "    Caller->>Package: TODO(docs) call",
        "    Package-->>Caller: TODO(docs) result",
        "```",
        "",
        "## Connections",
        "",
        generated("connections", blocks["connections"]),
        "",
        "## Examples",
        "",
        f"{PLACEHOLDER}: a short, runnable example of the main use, and one of an error case.",
        "",
        "```python",
        "# TODO(docs)",
        "```",
        "",
    ])  # fmt: skip


def render_architecture(project: Project) -> str:
    """A new architecture page."""
    return "\n".join([
        "# Architecture",
        "",
        GENERATED_NOTE,
        "",
        "## Overview",
        "",
        f"{PLACEHOLDER}: what the application does, for whom, and its entry points "
        "(CLI, HTTP API, workers).",
        "",
        "## Components",
        "",
        f"{PLACEHOLDER}: the layers and the rule for which may import which.",
        "",
        generated("components", render_components(project)),
        "",
        "## Scenarios",
        "",
        f"{PLACEHOLDER}: one sequence diagram per scenario, end to end: the happy path, "
        "invalid input, each external dependency failing, retries and fallbacks, "
        "and the limits that stop runaway work.",
        "",
        "### Happy path",
        "",
        "```mermaid",
        "sequenceDiagram",
        "    actor User",
        "    participant Entry as TODO(docs) entry point",
        "    User->>Entry: TODO(docs) request",
        "    Entry-->>User: TODO(docs) response",
        "```",
        "",
    ])  # fmt: skip


def refresh(text: str, blocks: dict[str, str]) -> str:
    """Replace the body of every generated block present in ``text``."""

    def swap(match: re.Match[str]) -> str:
        name = match["name"]
        return generated(name, blocks[name]) if name in blocks else match[0]

    return BLOCK.sub(swap, text)


def write_outline(project: Project, *, force: bool = False) -> list[str]:
    """Create missing pages and refresh generated blocks; returns what changed."""
    pages = {project.page(name): name for name in project.packages}
    changes: list[str] = []
    for path, package in sorted(pages.items()):
        changes += update_file(path, render_page(project, package),
                               generated_blocks(project, package), force=force)  # fmt: skip
    if len(project.packages) > 1:
        blocks = {"components": render_components(project)}
        changes += update_file(project.architecture, render_architecture(project), blocks,
                               force=force)  # fmt: skip
    return changes


def update_file(path: Path, fresh: str, blocks: dict[str, str], *, force: bool) -> list[str]:
    """Write a new page, or refresh the generated blocks of an existing one."""
    if force or not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(fresh, encoding="utf-8")
        return [f"created {path}"]
    current = path.read_text(encoding="utf-8")
    if (updated := refresh(current, blocks)) != current:
        path.write_text(updated, encoding="utf-8")
        return [f"updated {path}"]
    return []


# ------------------------------------------------------------------ checks


def display(path: Path) -> str:
    """Path relative to the working directory when possible."""
    try:
        return str(path.resolve().relative_to(Path.cwd().resolve()))
    except ValueError:
        return str(path)


def line_of(text: str, offset: int) -> int:
    """1-based line number of a character offset."""
    return text.count("\n", 0, offset) + 1


@dataclass
class PageReport:
    """Collects findings for one page, honouring ignores and disabled codes."""

    path: Path
    text: str
    disabled: frozenset[str]
    findings: list[Finding] = field(default_factory=list)

    def __post_init__(self) -> None:
        ignored = {c.strip() for m in IGNORE.finditer(self.text) for c in m["codes"].split(",")}
        self.disabled = self.disabled | ignored

    def add(self, code: str, message: str, fix: str, line: int = 1) -> None:
        """Record a finding unless its code is disabled for this page."""
        if code not in self.disabled:
            self.findings.append(Finding(display(self.path), line, 1, code, message, fix))


def generated_spans(text: str) -> list[tuple[int, int]]:
    """Character ranges of the generated blocks."""
    return [match.span() for match in BLOCK.finditer(text)]


def diagram_type(body: str) -> str:
    """First keyword of a Mermaid diagram, skipping front matter, directives and comments."""
    lines = body.splitlines()
    if lines and lines[0].strip() == "---":  # YAML front matter
        closing = next((i for i, line in enumerate(lines[1:], 1) if line.strip() == "---"), 0)
        lines = lines[closing + 1 :]
    for line in lines:
        stripped = line.strip()
        if stripped and not stripped.startswith("%%"):
            return stripped.split()[0].rstrip(":;")
    return ""


def unclosed_blocks(body: str) -> int:
    """``alt``/``loop``/``subgraph``... openers minus ``end`` lines."""
    depth = 0
    for line in body.splitlines():
        words = line.strip().split()
        if words and words[0] in BLOCK_OPENERS:
            depth += 1
        elif words and words[0] == "end":
            depth -= 1
    return depth


FLOWCHARTS = frozenset({"flowchart", "graph"})


def mermaid_problem(kind: str, body: str) -> tuple[str, str] | None:
    """``(message, fix)`` for the first syntax mistake in a Mermaid block, if any."""
    if kind not in DIAGRAM_TYPES:
        return (f"unknown Mermaid diagram type {kind!r}",
                "start the block with flowchart, sequenceDiagram, classDiagram, "
                "stateDiagram-v2, erDiagram...")  # fmt: skip
    if kind in FLOWCHARTS and UNQUOTED_PARENS.search(body):
        return "flowchart label has unquoted parentheses", 'quote the label: A["call foo()"]'
    if kind in FLOWCHARTS and RESERVED_NODE.search(body):
        return ("flowchart uses a reserved word (call, click) as a node id",
                "rename the node, e.g. `generate[...]`")  # fmt: skip
    if kind == "sequenceDiagram" and ";" in body:
        return "';' ends a statement in a sequence diagram", "use a comma in message and note text"
    if unclosed_blocks(body) != 0:
        return (f"{kind} has unbalanced block/end lines",
                "close every alt/opt/loop/par/subgraph with `end`")  # fmt: skip
    return None


def check_python(report: PageReport, body: str, line: int) -> None:
    """A Python example must parse (PDC105); placeholders are reported by PDC109."""
    if PLACEHOLDER in body:
        return
    try:
        ast.parse(body)
    except SyntaxError as error:
        report.add("PDC105", f"Python example does not parse: {error.msg}",
                   "fix the example so readers can run it", line)  # fmt: skip


def check_fences(report: PageReport, *, require_flow: bool) -> None:
    """Mermaid validity (PDC104), parseable examples (PDC105), a flow diagram (PDC103)."""
    spans = generated_spans(report.text)
    flows = 0
    for match in FENCE.finditer(report.text):
        line = line_of(report.text, match.start())
        lang, body = match["lang"], match["body"]
        if lang in {"python", "py"}:
            check_python(report, body, line)
        if lang != "mermaid":
            continue
        kind = diagram_type(body)
        if problem := mermaid_problem(kind, body):
            report.add("PDC104", *problem, line)
        in_own = not any(start <= match.start() < end for start, end in spans)
        flows += kind in FLOW_TYPES and in_own
    if require_flow and not flows:
        report.add("PDC103", "no flow diagram explains how this works",
                   "add a Mermaid flowchart or sequenceDiagram (one per scenario) "
                   "outside the generated sections")  # fmt: skip


def check_sections(report: PageReport, required: Iterable[str]) -> None:
    """Every required ``##`` section is present (PDC107)."""
    titles = [m["title"].strip("` ").lower() for m in H2.finditer(report.text)]
    for section in required:
        if not any(title.startswith(section.lower()) for title in titles):
            fix = f"add a '## {section}' section (see the python-module-docs skill)"
            report.add("PDC107", f"missing section '## {section}'", fix)


def check_placeholders(report: PageReport) -> None:
    """No ``TODO(docs)`` left behind (PDC109)."""
    for match in re.finditer(re.escape(PLACEHOLDER), report.text):
        report.add("PDC109", "placeholder left on the page",
                   "replace it with the real explanation, diagram or example",
                   line_of(report.text, match.start()))  # fmt: skip
        return  # one per page is enough to send the agent back


def check_generated(report: PageReport, blocks: dict[str, str]) -> None:
    """Generated blocks match the code (PDC110)."""
    for match in BLOCK.finditer(report.text):
        expected = blocks.get(match["name"])
        if expected is not None and match["body"] != expected:
            report.add("PDC110", f"generated section '{match['name']}' is out of date",
                       "run `module_docs.py outline` to refresh it",
                       line_of(report.text, match.start()))  # fmt: skip


def check_symbols(report: PageReport, package: Package) -> None:
    """Every public symbol is mentioned (PDC102); no stale headings (PDC106)."""
    words = set(re.findall(r"[A-Za-z_]\w*", report.text))
    for symbol in package.symbols:
        missing = [symbol.name] if symbol.name not in words else []
        missing += [f"{symbol.name}.{m.name}" for m in symbol.members if m.name not in words]
        for name in missing:
            report.add("PDC102", f"`{name}` ({symbol.module}) is not documented",
                       "describe it in the Public API section (`module_docs.py outline` "
                       "generates the reference)")  # fmt: skip
    known = {s.name for s in package.symbols}
    for match in H3_SYMBOL.finditer(report.text):
        if match["name"] not in known:
            line = line_of(report.text, match.start())
            message = f"`{match['name']}` is documented but no longer exists"
            report.add("PDC106", message, "remove or rename its section", line)


def check_package_page(project: Project, package: str) -> list[Finding]:
    """All findings for one package."""
    path = project.page(package)
    disabled = frozenset(project.config.disable)
    if not path.exists():
        init = project.packages[package].path / "__init__.py"
        if "PDC101" in disabled:
            return []
        return [Finding(display(init), 1, 1, "PDC101", f"package {package} has no docs page",
                        f"run `module_docs.py outline`, then write {display(path)} "
                        "(python-module-docs skill)")]  # fmt: skip
    report = PageReport(path, path.read_text(encoding="utf-8"), disabled)
    check_sections(report, project.config.required_sections)
    check_fences(report, require_flow=True)
    check_placeholders(report)
    check_generated(report, generated_blocks(project, package))
    check_symbols(report, project.packages[package])
    return report.findings


def check_architecture(project: Project) -> list[Finding]:
    """Findings for the application-level page."""
    path, disabled = project.architecture, frozenset(project.config.disable)
    if len(project.packages) < MIN_PACKAGES_FOR_ARCHITECTURE:
        return []
    if not path.exists():
        if "PDC108" in disabled:
            return []
        return [Finding(display(path), 1, 1, "PDC108", "no architecture page",
                        "run `module_docs.py outline`, then describe the components and "
                        "one sequence diagram per scenario")]  # fmt: skip
    report = PageReport(path, path.read_text(encoding="utf-8"), disabled)
    check_sections(report, project.config.architecture_sections)
    check_fences(report, require_flow=True)
    check_placeholders(report)
    check_generated(report, {"components": render_components(project)})
    return report.findings


def check_project(project: Project, packages: set[str] | None = None) -> list[Finding]:
    """Check the given packages (all by default) and the architecture page."""
    selected = sorted(project.packages if packages is None else packages)
    findings = [f for name in selected for f in check_package_page(project, name)]
    if selected:
        findings += check_architecture(project)
    return findings


def group_by_project(paths: Iterable[Path]) -> dict[Path, list[Path]]:
    """Targets grouped by the project (nearest pyproject.toml) they belong to."""
    groups: dict[Path, list[Path]] = defaultdict(list)
    for path in paths:
        resolved = path.resolve()
        root = find_project_root(resolved) or (resolved if resolved.is_dir() else resolved.parent)
        groups[root].append(resolved)
    return groups


def check_paths(paths: Iterable[Path], config: DocsConfig | None = None) -> list[Finding]:
    """Check the docs of the packages that contain ``paths`` (files or directories)."""
    findings: list[Finding] = []
    for root, targets in group_by_project(paths).items():
        resolved = config or load_docs_config(root)
        if not resolved.enabled:
            continue
        project = Project.load(root, resolved)
        whole = any(t.is_dir() and project.source_root.is_relative_to(t) for t in targets)
        findings += check_project(project, None if whole else project.packages_for(targets))
    return findings


# ------------------------------------------------------------------ CLI


def iter_lines(findings: list[Finding], fmt: str) -> Iterator[str]:
    """Findings in the requested format."""
    for finding in findings:
        yield finding.as_github() if fmt == "github" else finding.as_text()


def main(argv: list[str] | None = None) -> int:
    """CLI entry point."""
    parser = argparse.ArgumentParser(description="Generate and check module documentation.")
    commands = parser.add_subparsers(dest="command", required=True)
    outline = commands.add_parser("outline", help="create missing pages, refresh generated parts")
    outline.add_argument("project", nargs="?", type=Path, default=Path())
    outline.add_argument("--force", action="store_true", help="overwrite existing pages")
    outline.add_argument("--print", dest="show", metavar="PACKAGE", help="print one page")
    check = commands.add_parser("check", help="report missing or stale documentation")
    check.add_argument("paths", nargs="*", type=Path, default=[Path()])
    check.add_argument("--format", choices=("text", "github"), default="text")
    args = parser.parse_args(argv)
    if args.command == "outline":
        root = find_project_root(args.project.resolve()) or args.project.resolve()
        project = Project.load(root, load_docs_config(root))
        if args.show:
            print(render_page(project, args.show))
            return 0
        for change in write_outline(project, force=args.force) or ["docs are up to date"]:
            print(change)
        return 0
    findings = check_paths(args.paths)
    for line in iter_lines(findings, args.format):
        print(line)
    if findings:
        print(f"\n{len(findings)} documentation issue(s). See the python-module-docs skill.",
              file=sys.stderr)  # fmt: skip
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())

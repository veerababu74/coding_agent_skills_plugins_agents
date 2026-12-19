#!/usr/bin/env python3
"""Security checker: flags web-framework and crypto mistakes that generic linters miss.

Complements ``ruff --select S`` (bandit rules: ``eval``, ``pickle``, ``shell=True``,
``verify=False``...). These rules target the mistakes AI-written REST services
actually make: wildcard CORS with credentials, unverified JWTs, string-built SQL,
fast hashes for passwords, secrets in logs, exception text sent to clients.

Usage::

    python security_check.py src/              # exit code 1 if anything is found
    python security_check.py app.py --format github

==========  ==============================================================
PCS101      CORS allows any origin together with credentials
PCS102      JWT decoded without signature verification or pinned algorithms
PCS103      Insecure Django setting (DEBUG=True, ALLOWED_HOSTS=["*"])
PCS104      CSRF protection disabled (``csrf_exempt``)
PCS105      Non-constant HTML marked safe (XSS)
PCS106      SQL built from strings passed to execute/raw/text (SQL injection)
PCS107      Password hashed with a fast hash (use argon2 / bcrypt)
PCS108      Secret compared with ``==`` (timing attack; use hmac.compare_digest)
PCS109      Serializer/form exposes ``fields = "__all__"`` (mass assignment)
PCS110      Secret value written to a log
PCS111      ``random`` used to make a token/secret (use ``secrets``)
PCS112      Exception details returned to the client
==========  ==============================================================

Silence one finding on its line with ``# security: ignore[PCS106] <reason>``.
Disable rules project-wide in ``[tool.pycraft.security] disable = [...]``.
Stdlib only; Python 3.11+. Shares its rule engine with ``design_check``.
"""

# CLI output goes to stdout by design.
# ruff: noqa: T201, RUF100

from __future__ import annotations

import argparse
import ast
import re
import sys
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from design_check import (
    DesignConfig,
    Finding,
    ModuleContext,
    Rule,
    RuleWalker,
    Scope,
    dotted_name,
    iter_python_files,
    load_config,
)

SECTION = "security"
SENSITIVE = re.compile(
    r"(?:^|_)(?:password|passwd|pwd|secret|token|api_?key|signature|sig|hmac|mac|digest|"
    r"authorization|credentials?|private_key)$",
    re.IGNORECASE,
)
PASSWORDISH = re.compile(r"(?:^|_)(?:password|passwd|pwd|passphrase)s?$", re.IGNORECASE)
FAST_HASHES = frozenset({
    "hashlib.md5", "hashlib.sha1", "hashlib.sha224", "hashlib.sha256", "hashlib.sha384",
    "hashlib.sha512", "hashlib.blake2b", "hashlib.blake2s", "hashlib.new",
    "md5", "sha1", "sha256", "sha512",
})  # fmt: skip
SQL_SINKS = frozenset({"execute", "executemany", "executescript", "raw", "text", "extra"})
SAFE_MARKERS = frozenset({"mark_safe", "Markup", "markupsafe.Markup", "SafeString"})
LOG_METHODS = frozenset({"debug", "info", "warning", "warn", "error", "exception", "critical"})
RESPONSE_CALLS = frozenset({
    "HTTPException", "JSONResponse", "Response", "PlainTextResponse", "HTMLResponse",
    "jsonify", "make_response", "abort", "JsonResponse", "HttpResponse",
    "HttpResponseBadRequest", "HttpResponseServerError", "ValidationError", "APIException",
})  # fmt: skip
DEV_SETTINGS = re.compile(r"(?:dev|local|test)", re.IGNORECASE)


def last_name(node: ast.AST) -> str:
    """Final identifier of a Name/Attribute (``self.api_token`` -> ``api_token``)."""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return ""


def is_sensitive(node: ast.AST) -> bool:
    """True for a variable or attribute whose name says it holds a secret."""
    return bool(SENSITIVE.search(last_name(node)))


def keyword(call: ast.Call, name: str) -> ast.expr | None:
    """Value of keyword argument ``name``, if given."""
    return next((kw.value for kw in call.keywords if kw.arg == name), None)


def is_true(node: ast.AST | None) -> bool:
    """True for the literal ``True``."""
    return isinstance(node, ast.Constant) and node.value is True


def is_false(node: ast.AST | None) -> bool:
    """True for the literal ``False``."""
    return isinstance(node, ast.Constant) and node.value is False


def contains_wildcard(node: ast.AST | None) -> bool:
    """True when a literal (or list/tuple/set of literals) contains ``"*"``."""
    if node is None:
        return False
    return any(isinstance(n, ast.Constant) and n.value in {"*", ".*"} for n in ast.walk(node))


def is_built_string(node: ast.AST) -> bool:
    """f-string, ``%``/``+`` concatenation or ``.format()`` call: a string built at runtime."""
    if isinstance(node, ast.JoinedStr):
        return any(isinstance(v, ast.FormattedValue) for v in node.values)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mod | ast.Add):
        return not (isinstance(node.left, ast.Constant) and isinstance(node.right, ast.Constant))
    return isinstance(node, ast.Call) and last_name(node.func) == "format"


def is_harmless_constant(node: ast.AST) -> bool:
    """None, booleans, numbers and empty strings: comparing to these leaks nothing."""
    return isinstance(node, ast.Constant) and (
        node.value is None or isinstance(node.value, bool | int | float) or node.value == ""
    )


# ------------------------------------------------------------------ rules


class CorsWildcardRule:
    """PCS101: ``allow_origins=["*"]`` with ``allow_credentials=True`` (or Django equivalent)."""

    node_types: tuple[type[ast.AST], ...] = (ast.Call, ast.Assign)
    message = "CORS allows every origin with credentials: any site can act as the user"
    fix = "list the trusted origins explicitly (from settings), never '*' with credentials"

    def check(self, node: Any, scope: Scope, ctx: ModuleContext) -> None:  # noqa: ANN401 - narrowed below
        """Flag FastAPI/Starlette/Flask-CORS calls and django-cors-headers settings."""
        if isinstance(node, ast.Call):
            origins = keyword(node, "allow_origins") or keyword(node, "origins")
            regex = keyword(node, "allow_origin_regex")
            credentials = keyword(node, "allow_credentials") or keyword(
                node, "supports_credentials"
            )
            if (contains_wildcard(origins) or contains_wildcard(regex)) and is_true(credentials):
                ctx.report(node, "PCS101", self.message, self.fix)
        elif scope.is_module_level and is_true(node.value):
            names = {last_name(t) for t in node.targets}
            if names & {"CORS_ALLOW_ALL_ORIGINS", "CORS_ORIGIN_ALLOW_ALL"}:
                ctx.report(node, "PCS101", "CORS_ALLOW_ALL_ORIGINS=True", self.fix)


class JwtVerificationRule:
    """PCS102: ``jwt.decode`` that skips the signature or lets the token pick its algorithm."""

    node_types: tuple[type[ast.AST], ...] = (ast.Call,)
    fix = "jwt.decode(token, key, algorithms=['RS256' or 'HS256'], audience=..., issuer=...)"

    def check(self, node: ast.Call, scope: Scope, ctx: ModuleContext) -> None:  # noqa: ARG002
        """Flag ``verify_signature: False``, ``verify=False`` and missing ``algorithms``."""
        if not dotted_name(node.func).endswith("jwt.decode"):
            return
        options = keyword(node, "options")
        disabled = is_false(keyword(node, "verify")) or (
            isinstance(options, ast.Dict)
            and any(
                isinstance(k, ast.Constant) and k.value == "verify_signature" and is_false(v)
                for k, v in zip(options.keys, options.values, strict=True)
            )
        )
        if disabled:
            ctx.report(node, "PCS102", "JWT decoded without verifying its signature", self.fix)
        elif keyword(node, "algorithms") is None:
            ctx.report(node, "PCS102", "jwt.decode without algorithms=[...]", self.fix)


class DjangoSettingsRule:
    """PCS103: ``DEBUG = True`` / ``ALLOWED_HOSTS = ["*"]`` outside dev/test settings."""

    node_types: tuple[type[ast.AST], ...] = (ast.Assign,)
    fix = "read it from the environment via typed settings; keep the unsafe value in dev only"

    def check(self, node: ast.Assign, scope: Scope, ctx: ModuleContext) -> None:
        """Only module-level assignments in settings modules that aren't dev/test."""
        if not scope.is_module_level or "settings" not in str(ctx.path):
            return
        if DEV_SETTINGS.search(ctx.path.stem):
            return
        names = {last_name(t) for t in node.targets}
        if "DEBUG" in names and is_true(node.value):
            ctx.report(node, "PCS103", "DEBUG = True in a settings module", self.fix)
        if "ALLOWED_HOSTS" in names and contains_wildcard(node.value):
            ctx.report(node, "PCS103", "ALLOWED_HOSTS accepts any host", self.fix)


class CsrfExemptRule:
    """PCS104: ``@csrf_exempt`` on a view."""

    node_types: tuple[type[ast.AST], ...] = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
    fix = "keep CSRF on for cookie-authenticated views; token-auth APIs: use DRF auth classes"

    def check(self, node: Any, scope: Scope, ctx: ModuleContext) -> None:  # noqa: ANN401, ARG002
        """Flag any decorator ending in ``csrf_exempt``/``csrf.exempt``."""
        for decorator in node.decorator_list:
            target = decorator.func if isinstance(decorator, ast.Call) else decorator
            name = dotted_name(target)
            if name.endswith(("csrf_exempt", "csrf.exempt")):
                ctx.report(decorator, "PCS104", "CSRF protection disabled", self.fix)


class MarkSafeRule:
    """PCS105: ``mark_safe(user_text)`` / ``Markup(f"...")``."""

    node_types: tuple[type[ast.AST], ...] = (ast.Call,)
    fix = "let the template escape it, or use format_html()/Markup.format() with arguments"

    def check(self, node: ast.Call, scope: Scope, ctx: ModuleContext) -> None:  # noqa: ARG002
        """Flag marking non-literal text as safe HTML."""
        name = dotted_name(node.func)
        is_marker = name in SAFE_MARKERS or name.endswith(".mark_safe")
        if is_marker and node.args and not isinstance(node.args[0], ast.Constant):
            ctx.report(node, "PCS105", "Non-constant HTML marked safe (XSS)", self.fix)


class SqlInjectionRule:
    """PCS106: SQL text built with f-strings/format/concatenation and then executed."""

    node_types: tuple[type[ast.AST], ...] = (ast.Call,)
    fix = "use bound parameters: execute('... WHERE id = %s', (id,)) or text(':id') + params"

    def check(self, node: ast.Call, scope: Scope, ctx: ModuleContext) -> None:  # noqa: ARG002
        """Flag sinks whose first argument is a runtime-built string."""
        if last_name(node.func) in SQL_SINKS and node.args and is_built_string(node.args[0]):
            ctx.report(node, "PCS106", "SQL built from strings (SQL injection)", self.fix)


class PasswordHashRule:
    """PCS107: ``hashlib.sha256(password)``: fast hashes are brute-forced in hours."""

    node_types: tuple[type[ast.AST], ...] = (ast.Call,)
    fix = "hash passwords with argon2-cffi (PasswordHasher) or bcrypt; never sha*/md5"

    def check(self, node: ast.Call, scope: Scope, ctx: ModuleContext) -> None:  # noqa: ARG002
        """Flag fast hashes whose input mentions a password."""
        if dotted_name(node.func) not in FAST_HASHES:
            return
        names = (last_name(n) for arg in node.args for n in ast.walk(arg))
        if any(PASSWORDISH.search(name) for name in names if name):
            ctx.report(node, "PCS107", "Password hashed with a fast hash", self.fix)


class TimingCompareRule:
    """PCS108: ``if token == expected``: ``==`` leaks how many characters matched."""

    node_types: tuple[type[ast.AST], ...] = (ast.Compare,)
    fix = "hmac.compare_digest(a, b) (or secrets.compare_digest)"

    def check(self, node: ast.Compare, scope: Scope, ctx: ModuleContext) -> None:  # noqa: ARG002
        """Flag equality between a secret-named value and anything non-trivial."""
        if len(node.ops) != 1 or not isinstance(node.ops[0], ast.Eq | ast.NotEq):
            return
        left, right = node.left, node.comparators[0]
        if is_harmless_constant(left) or is_harmless_constant(right):
            return
        if is_sensitive(left) or is_sensitive(right):
            ctx.report(node, "PCS108", "Secret compared with == (timing attack)", self.fix)


class MassAssignmentRule:
    """PCS109: ``class Meta: fields = "__all__"`` exposes every model column."""

    node_types: tuple[type[ast.AST], ...] = (ast.ClassDef,)
    fix = "list the fields explicitly; mark server-owned ones read_only_fields"

    def check(self, node: ast.ClassDef, scope: Scope, ctx: ModuleContext) -> None:  # noqa: ARG002
        """Flag ``fields = "__all__"`` inside a ``Meta`` class."""
        if node.name != "Meta":
            return
        for statement in node.body:
            if (
                isinstance(statement, ast.Assign)
                and "fields" in {last_name(t) for t in statement.targets}
                and isinstance(statement.value, ast.Constant)
                and statement.value.value == "__all__"
            ):
                ctx.report(statement, "PCS109", 'fields = "__all__" (mass assignment)', self.fix)


class SecretLoggingRule:
    """PCS110: ``logger.info("login %s", password)`` writes the secret to the logs."""

    node_types: tuple[type[ast.AST], ...] = (ast.Call,)
    fix = "log an identifier (user id, key id), never the secret; RedactingFilter is a backstop"

    def check(self, node: ast.Call, scope: Scope, ctx: ModuleContext) -> None:  # noqa: ARG002
        """Flag logger calls whose arguments reference a secret-named value."""
        func = node.func
        if not (isinstance(func, ast.Attribute) and func.attr in LOG_METHODS):
            return
        if "log" not in dotted_name(func.value).lower():
            return
        values = [*node.args, *(kw.value for kw in node.keywords)]
        if any(is_sensitive(n) for value in values for n in ast.walk(value)):
            ctx.report(node, "PCS110", "Secret value written to a log", self.fix)


class InsecureRandomRule:
    """PCS111: ``token = random.choice(...)``: ``random`` is predictable."""

    node_types: tuple[type[ast.AST], ...] = (ast.Assign, ast.AnnAssign, ast.Return)
    fix = "secrets.token_urlsafe(32) / secrets.token_hex() / secrets.choice()"

    def check(self, node: Any, scope: Scope, ctx: ModuleContext) -> None:  # noqa: ANN401 - assign/return
        """Flag secret-named targets (or secret-making functions) fed by ``random.*``."""
        value = node.value
        if value is None or not _uses_random(value):
            return
        if isinstance(node, ast.Return):
            secretive = bool(scope.functions) and bool(
                re.search(r"token|secret|password|otp|nonce|key", scope.functions[-1], re.I)
            )
        elif isinstance(node, ast.Assign):
            secretive = any(is_sensitive(t) or "otp" in last_name(t) for t in node.targets)
        else:
            secretive = is_sensitive(node.target) or "otp" in last_name(node.target)
        if secretive:
            ctx.report(node, "PCS111", "random used to make a secret", self.fix)


def _uses_random(node: ast.AST) -> bool:
    return any(
        isinstance(n, ast.Call) and dotted_name(n.func).startswith("random.")
        for n in ast.walk(node)
    )


class ExceptionLeakRule:
    """PCS112: ``except Exception as exc: raise HTTPException(500, str(exc))``."""

    node_types: tuple[type[ast.AST], ...] = (ast.ExceptHandler,)
    fix = "log the exception server-side; return a generic problem+json with a request id"

    def check(self, node: ast.ExceptHandler, scope: Scope, ctx: ModuleContext) -> None:  # noqa: ARG002
        """Flag response/HTTP-error constructors in the handler that use the exception."""
        for inner in (n for statement in node.body for n in ast.walk(statement)):
            if not isinstance(inner, ast.Call) or last_name(inner.func) not in RESPONSE_CALLS:
                continue
            values = [*inner.args, *(kw.value for kw in inner.keywords)]
            if any(_mentions_exception(v, node.name) for v in values):
                ctx.report(inner, "PCS112", "Exception details returned to the client", self.fix)


def _mentions_exception(value: ast.AST, name: str | None) -> bool:
    for n in ast.walk(value):
        if name and isinstance(n, ast.Name) and n.id == name:
            return True
        if isinstance(n, ast.Call) and dotted_name(n.func).startswith("traceback.format"):
            return True
    return False


RULES: tuple[type[Rule], ...] = (
    CorsWildcardRule,
    JwtVerificationRule,
    DjangoSettingsRule,
    CsrfExemptRule,
    MarkSafeRule,
    SqlInjectionRule,
    PasswordHashRule,
    TimingCompareRule,
    MassAssignmentRule,
    SecretLoggingRule,
    InsecureRandomRule,
    ExceptionLeakRule,
)


# ------------------------------------------------------------------ public API


def load_security_config(start: Path) -> DesignConfig:
    """Read ``[tool.pycraft.security]`` (``disable``, ``exclude_dirs``)."""
    return load_config(start, SECTION)


def check_source(source: str, path: Path, config: DesignConfig | None = None) -> list[Finding]:
    """Analyse one module's source text."""
    try:
        tree = ast.parse(source, filename=str(path))
    except SyntaxError:
        return []
    ctx = ModuleContext(path, source, config or DesignConfig(), ignore_marker=SECTION)
    RuleWalker(rule() for rule in RULES).walk(tree, ctx)
    return sorted(ctx.findings)


def check_paths(paths: Iterable[Path], config: DesignConfig | None = None) -> list[Finding]:
    """Analyse files and directories (tests are excluded by default)."""
    paths = list(paths)
    resolved = config or load_security_config(paths[0] if paths else Path.cwd())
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
    parser = argparse.ArgumentParser(description="Check Python code for security mistakes.")
    parser.add_argument("paths", nargs="*", type=Path, default=[Path()])
    parser.add_argument("--format", choices=("text", "github"), default="text")
    args = parser.parse_args(argv)
    findings = check_paths(args.paths)
    for finding in findings:
        print(finding.as_github() if args.format == "github" else finding.as_text())
    if findings:
        print(f"\n{len(findings)} security issue(s). See the python-security skill for each fix.",
              file=sys.stderr)  # fmt: skip
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())

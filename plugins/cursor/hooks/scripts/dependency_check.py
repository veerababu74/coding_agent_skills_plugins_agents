#!/usr/bin/env python3
"""Dependency checker: are the project's libraries current and free of known vulnerabilities?

AI agents write version numbers from memory, which is months or years old. This
asks PyPI for the truth:

==========  ==============================================================
PCV101      Dependency has no lower bound (``fastapi`` instead of ``fastapi>=X``)
PCV102      Lower bound is behind the latest release (major/minor)
PCV201      A locked (uv.lock) or minimum version has a published vulnerability
==========  ==============================================================

Usage::

    python dependency_check.py                     # checks ./pyproject.toml (+ uv.lock)
    python dependency_check.py requirements.txt
    python dependency_check.py --latest fastapi pydantic sqlalchemy   # print latest versions

Results are cached for 24 hours in ``~/.cache/pycraft`` (``PYCRAFT_CACHE_DIR``).
Use a mirror with ``PYCRAFT_PYPI_URL`` (default ``https://pypi.org/pypi``). Offline, it reports
nothing and exits 0: it never blocks work because the network is down.
Silence one line with ``# deps: ignore[PCV102] <reason>`` (requirements files)
or list codes in ``[tool.pycraft.deps] disable = [...]``. Stdlib only.
"""

# CLI output goes to stdout by design.
# ruff: noqa: T201, RUF100

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import tomllib
import urllib.error
import urllib.request
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from design_check import Finding, load_config

DEFAULT_PYPI_URL = "https://pypi.org/pypi"
CACHE_TTL_SECONDS = 24 * 3600
REQUEST_TIMEOUT_SECONDS = 5.0
HTTP_NOT_FOUND = 404
_REQUIREMENT = re.compile(
    r"^\s*(?P<name>[A-Za-z0-9][A-Za-z0-9._-]*)\s*(?:\[[^\]]*\])?(?P<spec>[^;#]*)"
)
_LOWER_BOUND = re.compile(r"(?:>=|==|~=|===)\s*(?P<version>[0-9][^,\s]*)")
_RELEASE = re.compile(r"^(\d+(?:\.\d+)*)")
_IGNORE = re.compile(r"#\s*deps:\s*ignore(?:\[(?P<codes>[A-Z0-9, ]+)\])?")


# ------------------------------------------------------------------ model


@dataclass(frozen=True)
class Requirement:
    """One declared dependency and where it was declared."""

    name: str
    minimum: str | None
    path: Path
    line: int
    ignored: frozenset[str] | None = None  # None: nothing ignored; empty: everything

    def is_ignored(self, code: str) -> bool:
        """True when the declaring line opts out of ``code``."""
        return self.ignored is not None and (not self.ignored or code in self.ignored)


@dataclass(frozen=True)
class Advisory:
    """A published vulnerability affecting one release."""

    ident: str
    fixed_in: tuple[str, ...]


def release(version: str) -> tuple[int, ...]:
    """Numeric release segment: ``"2.11.0rc1"`` -> ``(2, 11, 0)``."""
    match = _RELEASE.match(version)
    return tuple(int(part) for part in match.group(1).split(".")) if match else ()


def is_behind(minimum: str, latest: str) -> bool:
    """True when ``minimum`` trails ``latest`` by a major or minor release."""
    current, newest = release(minimum), release(latest)
    return (*current, 0, 0)[:2] < (*newest, 0, 0)[:2]


def safe_upgrade(version: str, advisories: Iterable[Advisory]) -> str | None:
    """Smallest release in ``version``'s major.minor series that fixes every advisory.

    ``None`` when some advisory has no fix in that series (upgrade to latest instead).
    """
    series = release(version)[:2]
    needed: list[tuple[int, ...]] = []
    for advisory in advisories:
        fixes = [release(fix) for fix in advisory.fixed_in if release(fix)[:2] == series]
        if not fixes:
            return None
        needed.append(min(fixes))
    return ".".join(map(str, max(needed))) if needed else None


def parse_requirement(text: str, path: Path, line: int) -> Requirement | None:
    """Parse a PEP 508 string (``name[extra]>=1.2; marker``); ``None`` for non-requirements."""
    stripped = text.strip()
    if not stripped or stripped.startswith(("#", "-", "git+", "http")):
        return None
    match = _REQUIREMENT.match(stripped)
    if not match:
        return None
    bound = _LOWER_BOUND.search(match.group("spec"))
    ignore = _IGNORE.search(text)
    ignored = None
    if ignore:
        codes = ignore.group("codes") or ""
        ignored = frozenset(c.strip() for c in codes.split(",") if c.strip())
    name = match.group("name").lower().replace("_", "-")
    return Requirement(name, bound.group("version") if bound else None, path, line, ignored)


# ------------------------------------------------------------------ reading projects


def _line_of(lines: list[str], needle: str) -> tuple[int, str]:
    """1-based line number and text of the first line containing ``needle``."""
    for number, text in enumerate(lines, start=1):
        if needle in text:
            return number, text
    return 1, needle


def pyproject_requirements(path: Path) -> list[Requirement]:
    """Runtime, optional and dependency-group requirements from pyproject.toml."""
    text = path.read_text(encoding="utf-8")
    data = tomllib.loads(text)
    project = data.get("project", {})
    declared: list[str] = list(project.get("dependencies", []))
    for group in (project.get("optional-dependencies", {}), data.get("dependency-groups", {})):
        for items in group.values():
            declared += [item for item in items if isinstance(item, str)]
    lines = text.splitlines()
    found = []
    for item in declared:
        number, source_line = _line_of(lines, item)
        if requirement := parse_requirement(item + _comment(source_line), path, number):
            found.append(requirement)
    return found


def _comment(line: str) -> str:
    """The trailing ``# ...`` part of a TOML line (carries ``deps: ignore``)."""
    return line[line.index("#") :] if "#" in line else ""


def requirements_txt(path: Path) -> list[Requirement]:
    """Requirements from a pip requirements file."""
    lines = path.read_text(encoding="utf-8").splitlines()
    parsed = (parse_requirement(text, path, n) for n, text in enumerate(lines, start=1))
    return [r for r in parsed if r is not None]


def locked_versions(project_dir: Path) -> dict[str, str]:
    """``name -> version`` from uv.lock, if present."""
    lock = project_dir / "uv.lock"
    if not lock.is_file():
        return {}
    try:
        packages = tomllib.loads(lock.read_text(encoding="utf-8")).get("package", [])
    except (OSError, tomllib.TOMLDecodeError):
        return {}
    return {p["name"]: p["version"] for p in packages if "version" in p and "name" in p}


def read_requirements(path: Path) -> list[Requirement]:
    """Dispatch on file type."""
    if path.name == "pyproject.toml":
        return pyproject_requirements(path)
    return requirements_txt(path)


# ------------------------------------------------------------------ package index


class PackageIndex(Protocol):
    """Where release and vulnerability data comes from (PyPI, a mirror, a test fake)."""

    def latest(self, name: str) -> str | None:
        """Latest release of ``name``; ``None`` when unknown or unreachable."""
        ...

    def advisories(self, name: str, version: str) -> list[Advisory]:
        """Published vulnerabilities affecting ``name==version``."""
        ...


class JsonCache:
    """A small time-limited JSON file cache."""

    def __init__(self, path: Path, ttl_seconds: float = CACHE_TTL_SECONDS) -> None:
        """Load existing entries; a corrupt cache is treated as empty."""
        self._path = path
        self._ttl = ttl_seconds
        try:
            self._entries: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self._entries = {}

    def get(self, key: str) -> Any:  # noqa: ANN401 - cached JSON values
        """Cached value, or ``None`` when missing or expired."""
        entry = self._entries.get(key)
        if not entry or time.time() - entry["at"] > self._ttl:
            return None
        return entry["value"]

    def put(self, key: str, value: object) -> None:
        """Store ``value`` and persist (best effort)."""
        self._entries[key] = {"at": time.time(), "value": value}
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            self._path.write_text(json.dumps(self._entries), encoding="utf-8")
        except OSError:
            pass


class PyPIIndex:
    """The PyPI JSON API, cached; every failure degrades to "unknown"."""

    def __init__(
        self,
        cache: JsonCache,
        base_url: str = DEFAULT_PYPI_URL,
        timeout: float = REQUEST_TIMEOUT_SECONDS,
    ) -> None:
        """``cache`` and ``base_url`` are injected so tests, CI and mirrors can control them."""
        self._cache = cache
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout
        self.reachable = True

    def latest(self, name: str) -> str | None:
        """``info.version`` of the project's JSON document."""
        data = self._fetch(name)
        return str(data["info"]["version"]) if data else None

    def advisories(self, name: str, version: str) -> list[Advisory]:
        """``vulnerabilities`` of the release's JSON document."""
        data = self._fetch(f"{name}/{version}")
        if data is None and len(release(version)) < 3:  # noqa: PLR2004 - "2.1" is published as "2.1.0"
            data = self._fetch(f"{name}/{version}.0")
        vulnerabilities = data.get("vulnerabilities", []) if data else []
        return [
            Advisory(str(v.get("id", "unknown")), tuple(v.get("fixed_in") or ()))
            for v in vulnerabilities
            if not v.get("withdrawn")
        ]

    def _fetch(self, path: str) -> dict[str, Any] | None:
        url = f"{self._base_url}/{path}/json"
        cached = self._cache.get(url)
        if cached is not None:
            return dict(cached) if cached else None
        if not self.reachable or not url.startswith(("https://", "http://")):
            return None
        try:
            with urllib.request.urlopen(  # noqa: S310 - scheme checked above
                url, timeout=self._timeout
            ) as response:
                document = json.load(response)
            data: dict[str, Any] = {  # keep only what we use; full documents are megabytes
                "info": {"version": document["info"]["version"]},
                "vulnerabilities": document.get("vulnerabilities", []),
            }
        except urllib.error.HTTPError as exc:
            data = {} if exc.code == HTTP_NOT_FOUND else None  # type: ignore[assignment]
        except (OSError, ValueError, KeyError):
            self.reachable = False  # offline: stop trying for this run
            return None
        if data is not None:
            self._cache.put(url, data)
        return data or None


def default_index() -> PyPIIndex:
    """PyPI (or ``PYCRAFT_PYPI_URL``) with the per-user cache (or ``PYCRAFT_CACHE_DIR``)."""
    cache_dir = Path(os.environ.get("PYCRAFT_CACHE_DIR", Path.home() / ".cache" / "pycraft"))
    base_url = os.environ.get("PYCRAFT_PYPI_URL", DEFAULT_PYPI_URL)
    return PyPIIndex(JsonCache(cache_dir / "pypi.json"), base_url)


# ------------------------------------------------------------------ checks


class DependencyChecker:
    """Compares declared/locked versions with what the index knows."""

    def __init__(self, index: PackageIndex, disable: Iterable[str] = ()) -> None:
        """``index`` is any PackageIndex; ``disable`` lists codes to skip."""
        self._index = index
        self._disable = frozenset(disable)

    def check_file(self, path: Path) -> list[Finding]:
        """All findings for one pyproject.toml or requirements file."""
        requirements = read_requirements(path)
        locked = locked_versions(path.parent)
        findings = [f for r in requirements for f in self._check(r, locked.get(r.name))]
        return [f for f in findings if f.code not in self._disable]

    def _check(self, requirement: Requirement, locked: str | None) -> Iterator[Finding]:
        latest = self._index.latest(requirement.name)
        if latest is None:
            return  # unknown package or offline: say nothing
        if requirement.minimum is None:
            yield self._finding(
                requirement, "PCV101", "has no lower bound",
                f'declare "{requirement.name}>={latest}" (uv add {requirement.name})',
            )  # fmt: skip
        elif is_behind(requirement.minimum, latest):
            yield self._finding(
                requirement, "PCV102", f"floor {requirement.minimum} is behind latest {latest}",
                f"raise to >={latest} after reading its changelog/migration guide",
            )  # fmt: skip
        version = locked or requirement.minimum
        if version:
            yield from self._vulnerabilities(requirement, version, latest)

    def _vulnerabilities(
        self, requirement: Requirement, version: str, latest: str
    ) -> Iterator[Finding]:
        advisories = self._index.advisories(requirement.name, version)
        if not advisories:
            return
        ids = ", ".join(a.ident for a in advisories[:3])
        more = f" +{len(advisories) - 3} more" if len(advisories) > 3 else ""  # noqa: PLR2004
        target = safe_upgrade(version, advisories) or latest
        yield self._finding(
            requirement, "PCV201",
            f"{version} has {len(advisories)} known vulnerabilities ({ids}{more})",
            f"upgrade to >={target}: uv lock --upgrade-package {requirement.name}",
        )  # fmt: skip

    @staticmethod
    def _finding(requirement: Requirement, code: str, problem: str, fix: str) -> Finding:
        message = f"{requirement.name}: {problem}"
        if requirement.is_ignored(code):
            code = f"-{code}"  # marked for removal below
        return Finding(str(requirement.path), requirement.line, 1, code, message, fix)


def check_files(paths: Iterable[Path], index: PackageIndex) -> list[Finding]:
    """Check each file; honour ``[tool.pycraft.deps] disable`` and line opt-outs."""
    findings: list[Finding] = []
    for path in paths:
        checker = DependencyChecker(index, load_config(path, "deps").disable)
        findings += [f for f in checker.check_file(path) if not f.code.startswith("-")]
    return findings


def default_targets(directory: Path) -> list[Path]:
    """pyproject.toml, else requirements*.txt, in ``directory``."""
    if (directory / "pyproject.toml").is_file():
        return [directory / "pyproject.toml"]
    return sorted(directory.glob("requirements*.txt"))


def main(argv: list[str] | None = None) -> int:
    """CLI entry point; returns 1 when findings exist."""
    parser = argparse.ArgumentParser(description="Check dependencies against PyPI.")
    parser.add_argument("paths", nargs="*", type=Path)
    parser.add_argument("--latest", nargs="+", metavar="PACKAGE", help="print latest versions")
    parser.add_argument("--format", choices=("text", "github"), default="text")
    args = parser.parse_args(argv)
    index = default_index()
    if args.latest:
        for name in args.latest:
            print(f"{name}=={index.latest(name) or 'unknown (offline or not on PyPI)'}")
        return 0
    findings = check_files(args.paths or default_targets(Path.cwd()), index)
    for finding in findings:
        print(finding.as_github() if args.format == "github" else finding.as_text())
    if not index.reachable:
        print("note: PyPI unreachable; dependency check skipped", file=sys.stderr)
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())

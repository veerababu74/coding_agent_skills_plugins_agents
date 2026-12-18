import json
import time
from pathlib import Path

import pytest
from dependency_check import (
    Advisory,
    DependencyChecker,
    JsonCache,
    PyPIIndex,
    check_files,
    is_behind,
    parse_requirement,
    safe_upgrade,
)

UNREACHABLE = "http://127.0.0.1:9"  # discard port: connection refused, instantly


class FakeIndex:
    """In-memory PackageIndex: latest versions and advisories per (name, version)."""

    def __init__(
        self,
        latest: dict[str, str],
        advisories: dict[tuple[str, str], list[Advisory]] | None = None,
    ) -> None:
        self._latest = latest
        self._advisories = advisories or {}

    def latest(self, name: str) -> str | None:
        return self._latest.get(name)

    def advisories(self, name: str, version: str) -> list[Advisory]:
        return self._advisories.get((name, version), [])


def write(path: Path, text: str) -> Path:
    path.write_text(text)
    return path


@pytest.mark.parametrize(
    ("text", "name", "minimum"),
    [
        ("fastapi>=0.110", "fastapi", "0.110"),
        ("Django[argon2] ~= 5.1 ; python_version >= '3.12'", "django", "5.1"),
        ("pydantic_settings==2.6.0  # pinned", "pydantic-settings", "2.6.0"),
        ("flask<4", "flask", None),
        ("requests", "requests", None),
    ],
)
def test_parse_requirement(text: str, name: str, minimum: str | None) -> None:
    requirement = parse_requirement(text, Path("r.txt"), 1)
    assert requirement is not None
    assert (requirement.name, requirement.minimum) == (name, minimum)


@pytest.mark.parametrize("text", ["", "# comment", "-r base.txt", "git+https://x/y.git"])
def test_parse_requirement_skips_non_requirements(text: str) -> None:
    assert parse_requirement(text, Path("r.txt"), 1) is None


@pytest.mark.parametrize(
    ("minimum", "latest", "behind"),
    [
        ("0.110", "0.115.2", True),
        ("2.9", "2.9.4", False),
        ("1", "2.0", True),
        ("3.1", "3.0", False),
    ],
)
def test_is_behind_compares_major_minor(minimum: str, latest: str, behind: bool) -> None:
    assert is_behind(minimum, latest) is behind


def test_safe_upgrade_prefers_same_series_fix() -> None:
    advisories = [Advisory("A", ("4.2.10", "5.0.2")), Advisory("B", ("4.2.14", "5.0.7"))]
    assert safe_upgrade("4.2.3", advisories) == "4.2.14"
    assert safe_upgrade("4.2.3", [*advisories, Advisory("C", ("5.2.1",))]) is None


def test_requirements_file_findings(tmp_path: Path) -> None:
    req = write(tmp_path / "requirements.txt", "fastapi>=0.100\nflask\nrequests==2.19.0\n")
    index = FakeIndex(
        {"fastapi": "0.115.2", "flask": "3.1.0", "requests": "2.32.3"},
        {("requests", "2.19.0"): [Advisory("GHSA-1", ("2.20.0",)), Advisory("GHSA-2", ())]},
    )

    findings = DependencyChecker(index).check_file(req)

    assert [(f.line, f.code) for f in findings] == [
        (1, "PCV102"), (2, "PCV101"), (3, "PCV102"), (3, "PCV201"),
    ]  # fmt: skip
    vulnerable = findings[-1]
    assert "2 known vulnerabilities (GHSA-1, GHSA-2)" in vulnerable.message
    assert ">=2.32.3" in vulnerable.fix  # GHSA-2 has no fix in 2.19.x: go to latest


def test_pyproject_groups_lockfile_and_ignores(tmp_path: Path) -> None:
    pyproject = write(
        tmp_path / "pyproject.toml",
        '[project]\nname = "x"\nversion = "0"\n'
        'dependencies = [\n  "django>=4.2",  # deps: ignore[PCV102] LTS\n]\n'
        '[dependency-groups]\ndev = ["pytest>=8.3"]\n',
    )
    write(tmp_path / "uv.lock", '[[package]]\nname = "django"\nversion = "4.2.1"\n')
    index = FakeIndex(
        {"django": "5.1.4", "pytest": "8.3.4"},
        {("django", "4.2.1"): [Advisory("PYSEC-1", ("4.2.17", "5.1.4"))]},
    )

    findings = check_files([pyproject], index)

    assert [(f.code, f.line) for f in findings] == [("PCV201", 5)]
    assert "4.2.1 has 1 known" in findings[0].message  # locked version, not the floor
    assert ">=4.2.17" in findings[0].fix


def test_disable_in_config_and_unknown_packages(tmp_path: Path) -> None:
    pyproject = write(
        tmp_path / "pyproject.toml",
        '[project]\nname = "x"\nversion = "0"\ndependencies = ["internal-lib", "attrs"]\n'
        '[tool.pycraft.deps]\ndisable = ["PCV101"]\n',
    )
    index = FakeIndex({"attrs": "24.2.0"})  # internal-lib: not on the index

    assert check_files([pyproject], index) == []


def test_pypi_index_offline_is_silent(tmp_path: Path) -> None:
    index = PyPIIndex(JsonCache(tmp_path / "c.json"), base_url=UNREACHABLE, timeout=1)

    assert index.latest("fastapi") is None
    assert index.advisories("fastapi", "0.1.0") == []
    assert index.reachable is False


def test_pypi_index_reads_cache_without_network(tmp_path: Path) -> None:
    cache = JsonCache(tmp_path / "c.json")
    cache.put(f"{UNREACHABLE}/fastapi/json", {"info": {"version": "9.9.9"}})
    cache.put(
        f"{UNREACHABLE}/fastapi/1.0.0/json",
        {"vulnerabilities": [{"id": "X", "fixed_in": ["1.0.1"]}, {"id": "W", "withdrawn": "y"}]},
    )
    index = PyPIIndex(JsonCache(tmp_path / "c.json"), base_url=UNREACHABLE)

    assert index.latest("fastapi") == "9.9.9"
    assert index.advisories("fastapi", "1.0") == [Advisory("X", ("1.0.1",))]  # 1.0 -> 1.0.0


def test_cache_expires(tmp_path: Path) -> None:
    path = tmp_path / "c.json"
    path.write_text(json.dumps({"k": {"at": time.time() - 100, "value": 1}}))

    assert JsonCache(path, ttl_seconds=1000).get("k") == 1
    assert JsonCache(path, ttl_seconds=10).get("k") is None
    write(path, "not json")
    assert JsonCache(path).get("k") is None

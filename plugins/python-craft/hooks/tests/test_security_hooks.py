import json
import shutil
import subprocess
from pathlib import Path

import pytest
from conftest import run_hook

needs_ruff = pytest.mark.skipif(shutil.which("ruff") is None, reason="ruff not installed")
OFFLINE = {"PYCRAFT_PYPI_URL": "http://127.0.0.1:9"}

SQL_INJECTION = "def find(cursor, name):\n    cursor.execute(f\"SELECT 1 WHERE n = '{name}'\")\n"


def edit_event(path: Path) -> dict[str, object]:
    return {"tool_input": {"file_path": str(path)}, "cwd": str(path.parent)}


def test_security_gate_reports_vulnerabilities(tmp_path: Path) -> None:
    target = tmp_path / "repo.py"
    target.write_text(SQL_INJECTION)

    result = run_hook("security_gate.py", edit_event(target))

    assert result.code == 2
    assert "PCS106" in result.stderr
    assert "bound parameters" in result.stderr


def test_security_gate_skips_tests_and_safe_code(tmp_path: Path) -> None:
    (tmp_path / "tests").mkdir()
    test_file = tmp_path / "tests" / "test_repo.py"
    test_file.write_text(SQL_INJECTION)
    safe = tmp_path / "safe.py"
    safe.write_text('def find(cur, name):\n    cur.execute("SELECT 1 WHERE n = %s", (name,))\n')

    assert run_hook("security_gate.py", edit_event(test_file)).code == 0
    assert run_hook("security_gate.py", edit_event(safe)).code == 0


@needs_ruff
def test_quality_gate_always_applies_bandit_rules(tmp_path: Path) -> None:
    target = tmp_path / "run.py"
    target.write_text("import subprocess\n\n\ndef go(cmd):\n    subprocess.run(cmd, shell=True)\n")
    (tmp_path / "tests").mkdir()
    test_file = tmp_path / "tests" / "test_x.py"
    test_file.write_text("def test_x():\n    assert True\n")

    flagged = run_hook("python_quality_gate.py", edit_event(target))
    allowed = run_hook("python_quality_gate.py", edit_event(test_file))

    assert "S602" in flagged.stderr
    assert allowed.code == 0  # assert is fine in tests


def test_dependency_gate_ignores_other_files_and_is_silent_offline(tmp_path: Path) -> None:
    pyproject = tmp_path / "pyproject.toml"
    pyproject.write_text('[project]\nname = "x"\nversion = "0"\ndependencies = ["fastapi"]\n')
    env = {**OFFLINE, "PYCRAFT_CACHE_DIR": str(tmp_path / "cache")}

    assert run_hook("dependency_gate.py", edit_event(tmp_path / "x.py"), env=env).code == 0
    result = run_hook("dependency_gate.py", edit_event(pyproject), env=env)
    assert (result.code, result.stderr) == (0, "")


def stop(project: Path, checks: str) -> str:
    result = run_hook(
        "stop_quality_gate.py",
        {"cwd": str(project)},
        env={"PYCRAFT_STOP_CHECKS": checks, "PYCRAFT_CACHE_DIR": str(project / ".c"), **OFFLINE},
    )
    return str(json.loads(result.stdout)["reason"]) if result.stdout else ""


def commit_all(project: Path) -> None:
    subprocess.run(["git", "add", "."], cwd=project, check=True)
    subprocess.run(["git", "commit", "-qm", "init"], cwd=project, check=True)


def test_stop_gate_security_check_covers_changed_files(git_repo: Path) -> None:
    (git_repo / "pyproject.toml").write_text('[project]\nname = "d"\nversion = "0"\n')
    commit_all(git_repo)
    (git_repo / "repo.py").write_text(SQL_INJECTION)

    reason = stop(git_repo, "security")

    assert "security check failed" in reason
    assert "PCS106" in reason


def test_stop_gate_requires_tests_for_changed_modules(git_repo: Path) -> None:
    (git_repo / "pyproject.toml").write_text('[project]\nname = "d"\nversion = "0"\n')
    commit_all(git_repo)
    (git_repo / "pricing.py").write_text("def price() -> int:\n    return 1\n")
    (git_repo / "constants.py").write_text("RATE = 1\n")  # nothing to test

    reason = stop(git_repo, "tests")
    assert "pricing.py" in reason
    assert "constants.py" not in reason

    (git_repo / "tests").mkdir()
    (git_repo / "tests" / "test_pricing.py").write_text("from pricing import price\n")
    assert stop(git_repo, "tests") == ""


def test_stop_gate_deps_only_when_dependency_files_change(git_repo: Path) -> None:
    (git_repo / "pyproject.toml").write_text('[project]\nname = "d"\nversion = "0"\n')
    commit_all(git_repo)
    (git_repo / "app.py").write_text("X = 1\n")

    assert stop(git_repo, "deps") == ""  # offline + nothing to report either way

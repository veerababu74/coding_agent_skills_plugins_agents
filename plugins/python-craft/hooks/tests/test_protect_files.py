import subprocess
from pathlib import Path

import pytest
from conftest import run_hook


def edit(path: Path) -> dict[str, object]:
    return {"tool_name": "Edit", "tool_input": {"file_path": str(path)}, "cwd": str(path.parent)}


@pytest.mark.parametrize(
    "name", [".env", ".env.production", "server.pem", "deploy.key", "id_rsa", "uv.lock",
             "poetry.lock", "credentials.json", "secrets.yaml"],
)  # fmt: skip
def test_blocks_protected_files(tmp_path: Path, name: str) -> None:
    result = run_hook("protect_files.py", edit(tmp_path / name))

    assert result.code == 2
    assert "Blocked edit" in result.stderr


@pytest.mark.parametrize("name", [".env.example", "settings.py", "README.md", "keys.py"])
def test_allows_normal_files(tmp_path: Path, name: str) -> None:
    assert run_hook("protect_files.py", edit(tmp_path / name)).code == 0


def test_blocks_git_internals(tmp_path: Path) -> None:
    assert run_hook("protect_files.py", edit(tmp_path / ".git" / "config")).code == 2


def test_committed_migration_is_blocked_but_new_one_allowed(git_repo: Path) -> None:
    migrations = git_repo / "orders" / "migrations"
    migrations.mkdir(parents=True)
    committed = migrations / "0001_initial.py"
    committed.write_text("# migration\n")
    subprocess.run(["git", "add", "."], cwd=git_repo, check=True)
    subprocess.run(["git", "commit", "-qm", "init"], cwd=git_repo, check=True)
    new = migrations / "0002_new.py"
    new.write_text("# new\n")

    blocked = run_hook("protect_files.py", edit(committed) | {"cwd": str(git_repo)})
    allowed = run_hook("protect_files.py", edit(new) | {"cwd": str(git_repo)})

    assert blocked.code == 2
    assert "new migration" in blocked.stderr
    assert allowed.code == 0


def test_codex_apply_patch_paths_are_checked(tmp_path: Path) -> None:
    patch = "*** Begin Patch\n*** Update File: .env\n@@\n-A=1\n+A=2\n*** End Patch"

    result = run_hook("protect_files.py", {"tool_input": {"input": patch}, "cwd": str(tmp_path)})

    assert result.code == 2


def test_bypass_env_var(tmp_path: Path) -> None:
    result = run_hook(
        "protect_files.py", edit(tmp_path / ".env"), env={"PYCRAFT_ALLOW_PROTECTED": "1"}
    )

    assert result.code == 0

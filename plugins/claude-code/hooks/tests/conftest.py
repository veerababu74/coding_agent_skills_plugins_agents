import json
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))


@dataclass(frozen=True)
class HookResult:
    code: int
    stdout: str
    stderr: str

    @property
    def json(self) -> dict[str, object]:
        data: dict[str, object] = json.loads(self.stdout)
        return data


def run_hook(
    script: str,
    event: dict[str, object],
    *,
    dialect: str = "claude",
    env: dict[str, str] | None = None,
    cwd: Path | None = None,
) -> HookResult:
    """Run a hook exactly as an agent would: JSON on stdin, exit code + streams out."""
    result = subprocess.run(
        [sys.executable, str(SCRIPTS / script), "--dialect", dialect],
        input=json.dumps(event),
        capture_output=True,
        text=True,
        check=False,
        cwd=cwd,
        env={**os.environ, "PYCRAFT_MODE": "full", **(env or {})},
        timeout=300,
    )
    return HookResult(result.returncode, result.stdout, result.stderr)


@pytest.fixture
def git_repo(tmp_path: Path) -> Path:
    for args in (["init", "-q"], ["config", "user.email", "t@t"], ["config", "user.name", "t"]):
        subprocess.run(["git", *args], cwd=tmp_path, check=True)
    return tmp_path

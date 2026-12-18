from pathlib import Path

import pytest
from conftest import run_hook

FAKE_AWS_KEY = "AKIA" + "Q" * 16  # built at runtime so this file never contains a key


def scan_file(path: Path, content: str, dialect: str = "claude") -> tuple[int, str]:
    path.write_text(content)
    result = run_hook(
        "secret_scan.py",
        {"tool_input": {"file_path": str(path)}, "cwd": str(path.parent)},
        dialect=dialect,
    )
    return result.code, result.stderr


@pytest.mark.parametrize(
    "content",
    [
        f'AWS_KEY = "{FAKE_AWS_KEY}"\n',
        "-----BEGIN RSA PRIVATE KEY-----\nabc\n",
        'DB_PASSWORD = "S3cr3tPassw0rd!"\n',
        'url = "postgres://admin:hunter22@db.internal:5432/app"\n',
        'token = "ghp_' + "a1B2" * 9 + '"\n',
    ],
)
def test_reports_secrets_without_echoing_them(tmp_path: Path, content: str) -> None:
    code, stderr = scan_file(tmp_path / "settings.py", content)

    assert code == 2
    assert "settings.py: line" in stderr
    assert "S3cr3tPassw0rd" not in stderr
    assert FAKE_AWS_KEY not in stderr


@pytest.mark.parametrize(
    "content",
    [
        'password = os.environ["DB_PASSWORD"]\n',
        'API_KEY = "changeme-in-production"\n',
        'token = "${GITHUB_TOKEN}"\n',
        'password = "short"\n',
        f'KEY = "{FAKE_AWS_KEY}"  # pycraft: allow-secret (documented test fixture)\n',
    ],
)
def test_ignores_placeholders_and_env_lookups(tmp_path: Path, content: str) -> None:
    assert scan_file(tmp_path / "config.py", content)[0] == 0


def test_skips_env_templates(tmp_path: Path) -> None:
    assert scan_file(tmp_path / ".env.example", 'SECRET_KEY="realLookingValue123"\n')[0] == 0


def test_cursor_dialect_reports_without_blocking(tmp_path: Path) -> None:
    code, stderr = scan_file(tmp_path / "a.py", f'K = "{FAKE_AWS_KEY}"\n', dialect="cursor")

    assert code == 0
    assert "AWS access key id" in stderr

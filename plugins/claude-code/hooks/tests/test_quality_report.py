import json
from pathlib import Path

import pytest
from quality_report import (
    DesignProbe,
    DocsProbe,
    Project,
    Section,
    SecurityProbe,
    UntestedProbe,
    build_report,
    has_behaviour,
    main,
    render_markdown,
    untested_modules,
)


class StubProbe:
    def __init__(self, section: Section) -> None:
        self._section = section

    def run(self, project: Project) -> Section:  # noqa: ARG002
        return self._section


def make_project(root: Path) -> Path:
    (root / "pyproject.toml").write_text('[project]\nname = "d"\nversion = "0"\n')
    package = root / "src" / "shop"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("")
    (package / "orders.py").write_text(
        "class OrderManager:\n"
        "    def find(self, cur, ident):\n"
        '        return cur.execute(f"SELECT * FROM o WHERE id={ident}")\n'
    )
    (package / "prices.py").write_text("def price() -> int:\n    return 1\n")
    (root / "tests").mkdir()
    (root / "tests" / "test_prices.py").write_text("from shop.prices import price\n")
    return root


def test_sections_sorted_by_priority_and_paths_relative(tmp_path: Path) -> None:
    project = Project(make_project(tmp_path))
    sections = build_report(project, [DesignProbe(), UntestedProbe(), SecurityProbe()])

    assert [s.name for s in sections] == ["security", "untested", "design"]
    security, untested, design = sections
    assert any("src/shop/orders.py:3:16 PCS106" in item for item in security.items)
    assert untested.items == ["src/shop/orders.py: no test imports this module"]
    assert design.items[0].startswith("src/shop/orders.py:1:1 PCD701")


def test_untested_modules_skips_tests_and_code_free_files(tmp_path: Path) -> None:
    root = make_project(tmp_path)
    files = list(root.rglob("*.py"))

    assert untested_modules(root, files) == ["src/shop/orders.py"]


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("def f() -> int:\n    return 1\n", True),
        ("class A:\n    def run(self) -> int:\n        return 1\n", True),
        ("class Port(Protocol):\n    def get(self) -> int:\n        ...\n", False),
        ('class AppError(Exception):\n    """Root error."""\n', False),
        ("RATE = 3\n", False),
    ],
)
def test_has_behaviour(source: str, expected: bool) -> None:
    assert has_behaviour(source) is expected


def test_markdown_has_summary_details_and_fix_plan() -> None:
    sections = [
        Section(1, "security", "python-security skill", ["a.py:1:1 PCS106 sql"]),
        Section(2, "dependencies", "python-dependencies skill", skipped="offline"),
        Section(6, "design", "python-refactor skill", [f"x{i}" for i in range(45)]),
    ]

    text = render_markdown(sections)

    assert "| 1 | security | **1 issue(s)** |" in text
    assert "| 2 | dependencies | skipped (offline) |" in text
    assert "... 5 more" in text
    assert "**Fix plan:** security -> design." in text


def test_markdown_all_green() -> None:
    assert "All checks pass." in render_markdown([Section(1, "security", "skill")])


def test_cli_json_and_exit_code(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    root = make_project(tmp_path)

    assert main([str(root), "--offline", "--json"]) == 1
    sections = {s["name"]: s for s in json.loads(capsys.readouterr().out)}
    assert sections["dependencies"]["skipped"] == "offline"
    assert sections["security"]["items"]


def test_stub_probes_allow_custom_checks(tmp_path: Path) -> None:
    custom = StubProbe(Section(0, "licenses", "legal", ["GPL dependency"]))

    assert build_report(Project(tmp_path), [custom])[0].items == ["GPL dependency"]


def test_modules_reached_through_conftest_and_imports_count_as_tested(tmp_path: Path) -> None:
    package = tmp_path / "src" / "app"
    (package / "api").mkdir(parents=True)
    (package / "__init__.py").write_text("")
    (package / "api" / "__init__.py").write_text("")
    (package / "api" / "factory.py").write_text("from .routes import router\n\ndef make(): ...\n")
    (package / "api" / "routes.py").write_text("from app.schemas import Out\n\ndef router(): ...\n")
    (package / "schemas.py").write_text(
        "class Out:\n    def dump(self) -> int:\n        return 1\n"
    )
    (package / "orphan.py").write_text("def unused() -> int:\n    return 1\n")
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "conftest.py").write_text("from app.api.factory import make\n")

    files = list((tmp_path / "src").rglob("*.py"))

    assert untested_modules(tmp_path, files) == ["src/app/orphan.py"]


def test_docs_probe_reports_missing_pages_and_respects_opt_out(tmp_path: Path) -> None:
    root = make_project(tmp_path)

    section = DocsProbe().run(Project(root))
    (root / "pyproject.toml").write_text(
        (root / "pyproject.toml").read_text() + "[tool.pycraft.docs]\nenabled = false\n"
    )
    disabled = DocsProbe().run(Project(root))

    assert section.priority == 10
    assert any("PDC101" in item for item in section.items)
    assert disabled.skipped
    assert not disabled.items

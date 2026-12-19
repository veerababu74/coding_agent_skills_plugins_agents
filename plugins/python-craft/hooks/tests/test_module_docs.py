import textwrap
from pathlib import Path

import pytest
from module_docs import (
    BLOCK,
    DocsConfig,
    Project,
    check_paths,
    load_docs_config,
    main,
    mermaid_type,
    render_page,
    write_outline,
)

PORTS = '''
"""Ports the core depends on."""
from typing import Protocol


class Clock(Protocol):
    """Tells the time."""

    zone: str

    def now(self) -> float:
        """Seconds since the epoch."""
        ...
'''

SERVICE = '''
"""Greeting use case."""
from dataclasses import dataclass

from shop.domain.ports import Clock


@dataclass
class Greeting:
    """A greeting for one person."""

    name: str
    loud: bool = False


class Greeter:
    """Greets people, politely."""

    def __init__(self, clock: Clock, *, prefix: str = "Hi") -> None:
        self._clock = clock

    def greet(self, name: str) -> Greeting:
        """Build a greeting."""
        return Greeting(name)

    @property
    def ready(self) -> bool:
        """True once configured."""
        return True


def shout(text: str | None = None) -> str:
    """Upper-case a message."""
    return (text or "").upper()
'''

ADAPTER = '''
"""Clock adapters."""
import time

import httpx

from shop.domain.ports import Clock


class SystemClock:
    """The real clock."""

    def __init__(self) -> None:
        self.zone = "UTC"

    def now(self) -> float:
        """Seconds since the epoch."""
        return time.time()
'''

FILLED = """
## Overview
Greets people.

## How it works
```mermaid
flowchart TD
    A["greet()"] --> B[Greeting]
```

## Connections
See the generated section.

## Examples
```python
print(shout("hi"))
```
"""


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(textwrap.dedent(text), encoding="utf-8")
    return path


@pytest.fixture
def project(tmp_path: Path) -> Path:
    write(tmp_path / "pyproject.toml", "[project]\nname = 'shop'\n")
    src = tmp_path / "src" / "shop"
    write(src / "__init__.py", '"""Shop application."""\n')
    write(src / "domain" / "__init__.py", '"""Pure business rules."""\n')
    write(src / "domain" / "ports.py", PORTS)
    write(src / "app" / "__init__.py", '"""Use cases."""\n')
    write(src / "app" / "greeter.py", SERVICE)
    write(src / "app" / "_private.py", "def hidden() -> None:\n    pass\n")
    write(src / "infra" / "__init__.py", "")
    write(src / "infra" / "clock.py", ADAPTER)
    write(tmp_path / "tests" / "__init__.py", "")
    write(tmp_path / "tests" / "test_x.py", "def test_x() -> None:\n    pass\n")
    return tmp_path


def load(root: Path) -> Project:
    return Project.load(root, DocsConfig())


def fill(page: Path) -> None:
    """Replace the placeholder narrative with real sections, keeping generated blocks."""
    blocks = "\n\n".join(match[0] for match in BLOCK.finditer(page.read_text()))
    page.write_text(f"# page\n\n## Public API\n\n{blocks}\n{FILLED}", encoding="utf-8")


def codes(root: Path, *paths: Path) -> list[str]:
    return [f.code for f in check_paths(list(paths) or [root])]


def test_discovers_packages_with_public_code(project: Path) -> None:
    packages = load(project).packages
    assert sorted(packages) == ["shop.app", "shop.domain", "shop.infra"]  # root has no code
    names = [s.name for s in packages["shop.app"].symbols]
    assert names == ["Greeting", "Greeter", "shout"]  # _private.py is skipped


def test_models_classes_and_functions(project: Path) -> None:
    app = load(project).packages["shop.app"]
    greeting, greeter, shout = app.symbols
    assert greeting.kind == "dataclass"
    assert greeting.signature == "Greeting(name: str, loud: bool = False)"
    assert greeter.signature == "Greeter(clock: Clock, *, prefix: str = 'Hi')"
    assert [(m.name, m.kind) for m in greeter.members] == [
        ("greet", "method"),
        ("ready", "property"),
    ]
    assert shout.signature == "shout(text: str | None = None) -> str"


def test_connections(project: Path) -> None:
    loaded = load(project)
    assert loaded.dependencies("shop.app") == ["shop.domain"]
    assert loaded.users("shop.domain") == ["shop.app", "shop.infra"]
    assert loaded.third_party("shop.infra") == ["httpx"]


def test_page_has_reference_diagrams_and_sections(project: Path) -> None:
    page = render_page(load(project), "shop.app")
    for expected in (
        "## Overview", "## Public API", "## How it works", "## Connections", "## Examples",
        "### `Greeter`",
        "| `greet` | method | `greet(name: str) -> Greeting` | Build a greeting. |",
        "`shout(text: str \\| None = None) -> str`",  # pipes escaped inside tables
        "classDiagram", "Greeter --> Clock : clock", "flowchart LR",
    ):  # fmt: skip
        assert expected in page


def test_class_diagram_shows_protocol_implementations(project: Path) -> None:
    page = render_page(load(project), "shop.domain")
    assert "<<interface>>" in page
    assert "Clock <|.. SystemClock" in page


def test_mermaid_type_simplifies_annotations() -> None:
    assert mermaid_type("list[Chunk] | None") == "list~Chunk~"
    assert mermaid_type("dict[str, int]") == "dict"
    assert mermaid_type("models.Answer") == "Answer"


def test_missing_pages_are_reported(project: Path) -> None:
    assert sorted(codes(project)) == ["PDC101", "PDC101", "PDC101", "PDC108"]


def test_outline_pages_still_need_writing(project: Path) -> None:
    changes = write_outline(load(project))
    assert len(changes) == 4  # three packages and the architecture page
    assert set(codes(project)) == {"PDC109"}  # placeholders, nothing else


def test_filled_page_passes(project: Path) -> None:
    write_outline(load(project))
    for page in (project / "docs" / "modules").glob("*.md"):
        fill(page)
    architecture = project / "docs" / "architecture.md"
    architecture.write_text(
        architecture.read_text().split("## Scenarios")[0].replace("TODO(docs)", "Note")
        + "## Scenarios\n```mermaid\nsequenceDiagram\n    A->>B: hi\n```\n"
    )
    assert codes(project) == []


def test_code_changes_make_generated_sections_stale(project: Path) -> None:
    test_filled_page_passes(project)
    greeter = project / "src" / "shop" / "app" / "greeter.py"
    source = greeter.read_text().replace("greet(self, name: str)", "greet(self, name: str, n: int)")
    greeter.write_text(source)
    assert set(codes(project)) == {"PDC110"}  # the API table and the class diagram
    assert main(["outline", str(project)]) == 0
    assert codes(project) == []


def test_undocumented_and_stale_symbols(project: Path) -> None:
    test_filled_page_passes(project)
    page = project / "docs" / "modules" / "shop.app.md"
    kept = [m[0] for m in BLOCK.finditer(page.read_text()) if m["name"] == "connections"]
    page.write_text(f"## Public API\n### `Greeter`\n### `Gone`\n{kept[0]}\n{FILLED}")
    found = check_paths([project])
    assert sorted({f.code for f in found}) == ["PDC102", "PDC106"]
    undocumented = {f.message.split("`")[1] for f in found if f.code == "PDC102"}
    assert undocumented == {"Greeter.ready"}  # the rest is named in the narrative


@pytest.mark.parametrize(
    ("fence", "code"),
    [
        ("```mermaid\nflowhcart TD\n  A --> B\n```", "PDC104"),
        ("```mermaid\nsequenceDiagram\n  alt ok\n  A->>B: x\n```", "PDC104"),
        ("```mermaid\nflowchart TD\n  A[call foo()] --> B\n```", "PDC104"),
        ("```mermaid\nflowchart TD\n  call[x] --> B\n```", "PDC104"),
        ("```mermaid\nsequenceDiagram\n  Note over A: a; b\n```", "PDC104"),
        ("```python\ndef broken(:\n```", "PDC105"),
    ],
)
def test_bad_fences(project: Path, fence: str, code: str) -> None:
    test_filled_page_passes(project)
    page = project / "docs" / "modules" / "shop.app.md"
    page.write_text(page.read_text() + "\n" + fence + "\n")
    assert codes(project) == [code]


def test_generated_diagrams_do_not_count_as_flow(project: Path) -> None:
    test_filled_page_passes(project)
    page = project / "docs" / "modules" / "shop.app.md"
    page.write_text(page.read_text().replace("flowchart TD\n    A[", "classDiagram\n    A["))
    assert "PDC103" in codes(project)


def test_missing_section_and_ignore_comment(project: Path) -> None:
    test_filled_page_passes(project)
    page = project / "docs" / "modules" / "shop.app.md"
    page.write_text(page.read_text().replace("## Examples", "## Samples"))
    assert codes(project) == ["PDC107"]
    page.write_text(
        page.read_text() + "\n<!-- docs: ignore[PDC107] examples are in the README -->\n"
    )
    assert codes(project) == []


def test_changed_file_checks_only_its_package(project: Path) -> None:
    write_outline(load(project))
    changed = project / "src" / "shop" / "app" / "greeter.py"
    pages = {Path(f.path).name for f in check_paths([changed])}
    assert pages == {"shop.app.md", "architecture.md"}


def test_files_outside_packages_need_no_docs(project: Path) -> None:
    script = write(project / "tools" / "run.py", "def main() -> None:\n    pass\n")
    assert codes(project, script) == []


def test_config_can_disable(project: Path) -> None:
    pyproject = project / "pyproject.toml"
    pyproject.write_text(pyproject.read_text() + "[tool.pycraft.docs]\nenabled = false\n")
    assert load_docs_config(project).enabled is False
    assert codes(project) == []


def test_config_moves_pages_and_disables_codes(project: Path) -> None:
    pyproject = project / "pyproject.toml"
    pyproject.write_text(
        pyproject.read_text()
        + '[tool.pycraft.docs]\ndocs-dir = "reference"\ndisable = ["PDC108"]\n'
    )
    assert load_docs_config(project).docs_dir == "reference"
    assert codes(project) == ["PDC101", "PDC101", "PDC101"]
    write_outline(Project.load(project, load_docs_config(project)))
    assert (project / "reference" / "shop.app.md").is_file()


def test_cli(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["check", str(project)]) == 1
    assert "PDC101" in capsys.readouterr().out
    assert main(["outline", str(project), "--print", "shop.app"]) == 0
    assert "# `shop.app`" in capsys.readouterr().out
    assert main(["outline", str(project)]) == 0
    assert main(["outline", str(project)]) == 0
    assert "docs are up to date" in capsys.readouterr().out

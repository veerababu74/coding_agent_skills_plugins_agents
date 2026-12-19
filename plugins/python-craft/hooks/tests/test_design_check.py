import textwrap
from pathlib import Path

import pytest
from conftest import run_hook
from design_check import DesignConfig, check_paths, check_source, load_config, main


def codes(
    source: str, path: str = "pkg/module.py", config: DesignConfig | None = None
) -> list[str]:
    findings = check_source(textwrap.dedent(source), Path(path), config)
    return [f.code for f in findings]


# --------------------------------------------------------------- SRP: size and parameters


def test_long_function_is_flagged_and_short_one_is_not() -> None:
    long_body = "\n".join(f"    x{i} = {i}" for i in range(31))
    short_body = "\n".join(f"    x{i} = {i}" for i in range(30))

    assert codes(f"def long_one():\n{long_body}\n") == ["PCD101"]
    assert codes(f'def short_one():\n    """Doc."""\n{short_body}\n') == []


def test_too_many_parameters_excludes_self() -> None:
    assert codes("def f(a, b, c, d, e, g): ...") == ["PCD102"]
    assert codes("class A:\n    def m(self, a, b, c, d, e): ...") == []
    assert codes("def f(a, b, *, c, d, e, g): ...") == ["PCD102"]


def test_positional_bool_flag_is_flagged_but_keyword_only_is_not() -> None:
    assert codes("def export(rows: list[str], compress: bool): ...") == ["PCD103"]
    assert codes("def export(rows: list[str], *, compress: bool = False): ...") == []
    assert codes("def _private(flag: bool): ...") == []


def test_large_class_and_many_public_methods() -> None:
    methods = "\n".join(f"    def m{i}(self) -> None: ..." for i in range(11))
    big = "\n".join(f"    a{i} = {i}" for i in range(201))

    assert codes(f"class Wide:\n{methods}\n") == ["PCD202"]
    assert codes(f"class Big:\n{big}\n") == ["PCD201"]


# --------------------------------------------------------------- OCP: growing conditionals


def test_if_elif_chain_on_string_kind_is_flagged() -> None:
    source = """
    def cost(method, weight):
        if method == "standard":
            return weight
        elif method == "express":
            return weight * 2
        elif method == "drone":
            return weight * 3
        return 0
    """
    assert codes(source) == ["PCD301"]


def test_isinstance_chain_is_flagged() -> None:
    source = """
    def area(shape):
        if isinstance(shape, Circle):
            return 1
        elif isinstance(shape, Square):
            return 2
        elif isinstance(shape, Triangle):
            return 3
    """
    assert codes(source) == ["PCD301"]


def test_short_or_mixed_conditionals_are_fine() -> None:
    source = """
    def f(kind, n):
        if kind == "a":
            return 1
        elif kind == "b":
            return 2
        if n > 3:
            return 3
        elif n < 0:
            return 4
        elif other == "x":
            return 5
    """
    assert codes(source) == []


def test_match_on_string_literals_is_flagged_but_enum_match_is_fine() -> None:
    literal = """
    def f(kind):
        match kind:
            case "a": return 1
            case "b": return 2
            case "c": return 3
    """
    enum = """
    def f(color):
        match color:
            case Color.RED: return 1
            case Color.GREEN: return 2
            case Color.BLUE: return 3
    """
    assert codes(literal) == ["PCD301"]
    assert codes(enum) == []


# --------------------------------------------------------------- LSP


def test_subclass_refusing_inherited_method_is_flagged() -> None:
    source = """
    class ReadOnlyRepository(Repository):
        def add(self, item):
            '''Not supported.'''
            raise NotImplementedError("read only")
    """
    assert codes(source) == ["PCD401"]


def test_abstract_methods_and_protocols_are_fine() -> None:
    source = """
    class Base(ABC):
        def run(self):
            raise NotImplementedError
    class Port(Protocol):
        def get(self): raise NotImplementedError
    class Child(Base):
        @abstractmethod
        def step(self): raise NotImplementedError
    class MyError(ValueError):
        def x(self): raise NotImplementedError
    """
    assert codes(source) == []


# --------------------------------------------------------------- DIP and layering


def test_business_logic_creating_infrastructure_is_flagged() -> None:
    source = """
    import requests
    class SyncOrders:
        def run(self):
            return requests.get("https://api")
    """
    assert codes(source, "src/app/application/sync.py") == ["PCD501"]
    assert codes(source, "src/app/infrastructure/client.py") == []


def test_constructor_creating_infrastructure_is_flagged_outside_composition_root() -> None:
    source = """
    class Repo:
        def __init__(self, url):
            self.engine = create_engine(url)
    """
    assert codes(source, "src/app/infrastructure/repo.py") == ["PCD501"]
    assert codes(source, "src/app/bootstrap.py") == []


def test_open_is_only_a_smell_in_core_layers() -> None:
    source = "def load(p):\n    return open(p).read()\n"

    assert codes(source, "src/app/domain/loader.py") == ["PCD501"]
    assert codes(source, "src/app/infrastructure/files.py") == []


def test_core_logic_reading_clock_or_env_is_flagged() -> None:
    source = """
    import os
    from datetime import datetime
    def due(sub):
        limit = os.environ["LIMIT"]
        token = os.getenv("TOKEN")
        return sub.expires < datetime.now()
    """
    assert codes(source, "src/app/domain/rules.py") == ["PCD502", "PCD502", "PCD502"]
    assert codes(source, "src/app/infrastructure/clock.py") == []


def test_domain_importing_frameworks_is_flagged() -> None:
    source = "import sqlalchemy\nfrom fastapi import Depends\nfrom decimal import Decimal\n"

    assert codes(source, "src/app/domain/models.py") == ["PCD503", "PCD503"]
    assert codes(source, "src/app/interfaces/api.py") == []


# --------------------------------------------------------------- state and naming


def test_global_statement_is_flagged() -> None:
    assert codes("COUNT = 0\ndef inc():\n    global COUNT\n    COUNT += 1\n") == ["PCD601"]


def test_singleton_is_flagged() -> None:
    source = """
    class Config:
        _instance = None
        def __new__(cls):
            if cls._instance is None:
                cls._instance = super().__new__(cls)
            return cls._instance
    """
    assert codes(source) == ["PCD602"]


def test_vague_names_are_flagged() -> None:
    assert codes("class OrderManager: ...") == ["PCD701"]
    assert codes("def process(data): ...") == ["PCD701"]
    assert codes("class OrderPricer: ...\ndef calculate_total(order): ...") == []
    assert codes("class Handler:\n    def handle(self, event): ...") == []  # methods are fine


def test_grab_bag_module_is_flagged() -> None:
    assert codes("def a(): ...", "pkg/utils.py") == ["PCD702"]


# --------------------------------------------------------------- suppression and config


def test_inline_ignore_with_and_without_codes() -> None:
    specific = "class OrderManager: ...  # design: ignore[PCD701] legacy public API\n"
    other_code = "class OrderManager: ...  # design: ignore[PCD101]\n"
    blanket = "class OrderManager: ...  # design: ignore\n"

    assert codes(specific) == []
    assert codes(other_code) == ["PCD701"]
    assert codes(blanket) == []


def test_config_from_pyproject_overrides_thresholds_and_disables(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(
        "[tool.pycraft.design]\nmax-params = 7\ndisable = ['PCD701']\n"
    )
    module = tmp_path / "pkg" / "m.py"
    module.parent.mkdir()
    module.write_text("def process(a, b, c, d, e, g): ...\n")

    config = load_config(module)

    assert config.max_params == 7
    assert check_paths([module], config) == []


def test_layer_detection_is_relative_to_project_root(tmp_path: Path) -> None:
    project = tmp_path / "services" / "shop"  # "services" above the root must not count
    (project / "src" / "shop" / "infrastructure").mkdir(parents=True)
    (project / "pyproject.toml").write_text("[project]\nname='shop'\n")
    module = project / "src" / "shop" / "infrastructure" / "clock.py"
    module.write_text("from datetime import datetime\ndef now():\n    return datetime.now()\n")

    assert check_paths([module]) == []


def test_syntax_errors_are_left_to_the_linter() -> None:
    assert codes("def broken(:\n") == []


# --------------------------------------------------------------- CLI and hook


def test_cli_exit_codes_and_excluded_dirs(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "pyproject.toml").write_text("[project]\nname='x'\n")
    (tmp_path / "good.py").write_text("def calculate_total(a: int) -> int:\n    return a\n")
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "helpers.py").write_text("def process(): ...\n")

    assert main([str(tmp_path)]) == 0

    (tmp_path / "bad.py").write_text("class ReportManager: ...\n")
    assert main([str(tmp_path), "--format", "github"]) == 1
    assert "::warning file=" in capsys.readouterr().out


def test_hook_feeds_findings_back_and_skips_tests(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text("[project]\nname='x'\n")
    target = tmp_path / "pricing.py"
    target.write_text(
        'def price(kind):\n    if kind == "a":\n        return 1\n    elif kind == "b":\n'
        '        return 2\n    elif kind == "c":\n        return 3\n'
    )
    test_file = tmp_path / "tests" / "test_x.py"
    test_file.parent.mkdir()
    test_file.write_text("class TestManager: ...\n")

    def event(path: Path) -> dict[str, object]:
        return {"tool_input": {"file_path": str(path)}, "cwd": str(tmp_path)}

    flagged = run_hook("design_gate.py", event(target))
    skipped = run_hook("design_gate.py", event(test_file))
    cursor = run_hook("design_gate.py", event(target), dialect="cursor")

    assert flagged.code == 2
    assert "PCD301" in flagged.stderr
    assert "Strategy" in flagged.stderr
    assert skipped.code == 0
    assert cursor.code == 0
    assert "PCD301" in cursor.stderr


@pytest.mark.parametrize(
    "tool",
    [
        "design_check",
        "security_check",
        "dependency_check",
        "ai_check",
        "framework_check",
        "module_docs",
    ],
)
def test_vendored_copies_match_the_source(tool: str) -> None:
    kit = Path(__file__).resolve().parents[4]
    source = (kit / f"plugins/python-craft/hooks/scripts/{tool}.py").read_text()
    template = kit / "plugins/python-craft/skills/python-scaffold/assets/project-template"
    copies = [
        template / f"tools/{tool}.py.tmpl",
        kit / f"examples/order-pricing/tools/{tool}.py",
        kit / f"examples/support-assistant/tools/{tool}.py",
        kit / f"examples/agent-frameworks/tools/{tool}.py",
    ]

    for copy in copies:
        assert copy.read_text() == source, f"{copy} is stale: re-copy {tool}.py (make sync-tools)"

import textwrap
from pathlib import Path

import pytest
from conftest import run_hook
from design_check import DesignConfig
from framework_check import check_paths, check_source, main


def codes(source: str, name: str = "models.py", config: DesignConfig | None = None) -> list[str]:
    findings = check_source(textwrap.dedent(source), Path(name), config)
    return [finding.code for finding in findings]


# ------------------------------------------------------------------ SQLAlchemy

MODERN_MODEL = """
    from datetime import datetime
    from decimal import Decimal
    from sqlalchemy import DateTime, Numeric
    from sqlalchemy.orm import DeclarativeBase, Mapped, WriteOnlyMapped, mapped_column, relationship

    class Base(DeclarativeBase):
        pass

    class Order(Base):
        __tablename__ = "orders"
        id: Mapped[int] = mapped_column(primary_key=True)
        total: Mapped[Decimal] = mapped_column(Numeric(12, 2))
        placed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
        lines: Mapped[list["Line"]] = relationship(lazy="raise")
        events: WriteOnlyMapped["Event"] = relationship()
"""


def test_modern_sqlalchemy_model_is_clean() -> None:
    assert codes(MODERN_MODEL) == []


def test_legacy_sqlalchemy_model() -> None:
    source = """
        from sqlalchemy import Column, DateTime, Float, Integer
        from sqlalchemy.orm import declarative_base, relationship

        Base = declarative_base()

        class Order(Base):
            __tablename__ = "orders"
            id = Column(Integer, primary_key=True)
            unit_price = Column(Float)
            created_at = Column(DateTime)
            events = relationship("Event", lazy="dynamic")
    """
    assert codes(source) == ["PCF103", "PCF101", "PCF101", "PCF105", "PCF101", "PCF106", "PCF107"]


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("amount: Mapped[float] = mapped_column()", ["PCF105"]),
        ("discount: Mapped[float | None]", ["PCF105"]),
        ("ratio: Mapped[float] = mapped_column()", []),
        ("tax: Mapped[Decimal] = mapped_column(Numeric(10, 2))", []),
        ("seen_at: Mapped[datetime] = mapped_column(DateTime())", ["PCF106"]),
        ("seen_at: Mapped[datetime] = mapped_column(sa.DateTime(timezone=True))", []),
    ],
)
def test_column_types(line: str, expected: list[str]) -> None:
    source = (
        f"import sqlalchemy as sa\nfrom sqlalchemy.orm import Mapped\nclass T(Base):\n    {line}\n"
    )
    assert codes(source) == expected


def test_session_query_and_create_all() -> None:
    source = """
        from sqlalchemy import select
        def load(session, db, df, engine, Base):
            session.query(Order).all()
            db.query(Order).first()
            df.query("a > 1")
            session.scalars(select(Order)).all()
            Base.metadata.create_all(engine)
    """
    assert codes(source, "repository.py") == ["PCF102", "PCF102", "PCF104"]


def test_sqlalchemy_rules_ignore_modules_without_sqlalchemy() -> None:
    source = """
        class Report:
            amount: float = 0.0
        def run(session, frame):
            return session.query("x"), frame.query("y > 1")
    """
    assert codes(source) == []


# ------------------------------------------------------------------ Pydantic


def test_pydantic_v1_model() -> None:
    source = """
        from pydantic import BaseModel, BaseSettings, parse_obj_as, root_validator, validator

        class User(BaseModel):
            name: str

            class Config:
                orm_mode = True

            @validator("name")
            def strip(cls, v):
                return v.strip()

            @root_validator(pre=True)
            def check(cls, values):
                return values

        def load(raw, row, user):
            User.parse_obj(raw)
            User.from_orm(row)
            parse_obj_as(list[User], raw)
            return user.dict(exclude_none=True)
    """
    assert codes(source) == [
        "PCF204", "PCF201", "PCF205", "PCF202", "PCF202", "PCF203", "PCF203", "PCF203", "PCF203",
    ]  # fmt: skip


def test_pydantic_v2_model_is_clean() -> None:
    source = """
        from typing import Self
        from pydantic import BaseModel, ConfigDict, field_validator, model_validator
        from pydantic_settings import BaseSettings, SettingsConfigDict

        class User(BaseModel):
            model_config = ConfigDict(from_attributes=True, extra="forbid")
            name: str

            @field_validator("name")
            @classmethod
            def strip(cls, v: str) -> str:
                return v.strip()

            @model_validator(mode="after")
            def check(self) -> Self:
                return self

        class Settings(BaseSettings):
            model_config = SettingsConfigDict(env_prefix="APP_")

        def dump(user: User, payload: dict) -> dict:
            return {**user.model_dump(mode="json"), **payload.copy(), **dict(a=1)}
    """
    assert codes(source) == []


def test_v1_config_keys_in_config_dict() -> None:
    source = (
        "from pydantic import ConfigDict\nC = ConfigDict(orm_mode=True, allow_mutation=False)\n"
    )
    assert codes(source) == ["PCF205", "PCF205"]


def test_dict_calls_outside_pydantic_modules_are_fine() -> None:
    assert codes("def f(row):\n    return row.dict()\n") == []


# ------------------------------------------------------------------ LangChain / LangGraph


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("from langchain.chains import LLMChain", ["PCF301"]),
        ("from langchain.memory import ConversationBufferMemory", ["PCF301"]),
        ("from langchain.agents import initialize_agent, AgentExecutor", ["PCF301"]),
        ("import langchain.llms", ["PCF301"]),
        ("from langchain_classic.chains import RetrievalQA", ["PCF301"]),
        ("from langchain.agents import create_agent", []),
        ("from langchain.chat_models import init_chat_model", []),
        ("from langchain_core.prompts import ChatPromptTemplate", []),
    ],
)
def test_removed_langchain_apis(line: str, expected: list[str]) -> None:
    assert codes(f"{line}\n", "agent.py") == expected


def test_create_react_agent() -> None:
    source = (
        "from langgraph.prebuilt import create_react_agent\n"
        "agent = create_react_agent(m, tools=[])\n"
    )
    assert codes(source, "agent.py") == ["PCF302"]


def test_agent_without_limits_and_retry_without_on_failure() -> None:
    source = """
        from langchain.agents import create_agent
        from langchain.agents.middleware import ModelRetryMiddleware
        agent = create_agent(model, tools=[], middleware=[ModelRetryMiddleware(max_retries=2)])
        bare = create_agent(model, tools=[])
    """
    assert codes(source, "agent.py") == ["PCF304", "PCF303", "PCF304"]


def test_agent_with_limits_is_clean() -> None:
    source = """
        from langchain.agents import create_agent
        from langchain.agents.middleware import ModelCallLimitMiddleware, ModelRetryMiddleware
        def build(model, extra):
            return create_agent(model, tools=[], middleware=[
                ModelCallLimitMiddleware(run_limit=5, exit_behavior="error"),
                ModelRetryMiddleware(max_retries=2, on_failure="error"),
            ])
        def build_from_list(model, middleware):
            return create_agent(model, tools=[], middleware=middleware)
    """
    assert codes(source, "agent.py") == []


def test_interrupt_needs_a_checkpointer() -> None:
    source = """
        import re
        from langgraph.types import interrupt
        PATTERN = re.compile("x")
        app = graph.compile()
        durable = graph.compile(checkpointer=saver)
    """
    assert codes(source, "workflow.py") == ["PCF305"]
    assert codes("app = graph.compile()\n", "workflow.py") == []


# ------------------------------------------------------------------ Google ADK


def test_adk_rules() -> None:
    source = """
        from google.adk.agents import LlmAgent, SequentialAgent
        from google.adk.runners import InMemoryRunner
        from google.adk.sessions import InMemorySessionService
        a = LlmAgent(name="a", model=m, output_schema=Out)
        b = LlmAgent(name="b", model=m, output_schema=Out, output_key="out")
        flow = SequentialAgent(name="f", sub_agents=[a, b])
        runner = InMemoryRunner(agent=a)
        sessions = InMemorySessionService()
    """
    assert codes(source, "agents.py") == ["PCF401", "PCF403", "PCF402", "PCF402"]
    assert codes(source, "bootstrap.py") == ["PCF401", "PCF403", "PCF402"]


def test_adk_rules_ignore_other_agent_classes() -> None:
    source = "from mylib import Agent, SequentialAgent\n"
    source += "a = Agent(output_schema=Out)\nSequentialAgent()\n"
    assert codes(source, "agents.py") == []


# ------------------------------------------------------------------ engine, CLI, hook


def test_ignore_comment_and_disable() -> None:
    line = "from langchain.chains import LLMChain"
    assert codes(f"{line}  # frameworks: ignore[PCF301] migration shim\n") == []
    assert codes(f"{line}\n", config=DesignConfig(disable=("PCF301",))) == []


def test_syntax_errors_are_ignored() -> None:
    assert codes("def broken(:\n") == []


def test_check_paths_skips_tests_and_migrations(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    legacy = "from sqlalchemy.orm import declarative_base\nBase = declarative_base()\n"
    (tmp_path / "pyproject.toml").write_text("[tool.pycraft.frameworks]\ndisable = []\n")
    (tmp_path / "models.py").write_text(legacy)
    for folder in ("tests", "migrations"):
        (tmp_path / folder).mkdir()
        (tmp_path / folder / "x.py").write_text(legacy)
    assert [f.code for f in check_paths([tmp_path])] == ["PCF103"]
    assert main([str(tmp_path), "--format", "github"]) == 1
    assert "::warning" in capsys.readouterr().out
    (tmp_path / "models.py").write_text("x = 1\n")
    assert main([str(tmp_path)]) == 0


def test_framework_gate_reports_and_skips_tests(tmp_path: Path) -> None:
    target = tmp_path / "schemas.py"
    target.write_text("from pydantic import BaseSettings\n")
    (tmp_path / "tests").mkdir()
    test_file = tmp_path / "tests" / "test_schemas.py"
    test_file.write_text(target.read_text())

    def event(path: Path) -> dict[str, object]:
        return {"tool_input": {"file_path": str(path)}, "cwd": str(path.parent)}

    flagged = run_hook("framework_gate.py", event(target))
    assert flagged.code == 2
    assert "PCF204" in flagged.stderr
    assert run_hook("framework_gate.py", event(test_file)).code == 0

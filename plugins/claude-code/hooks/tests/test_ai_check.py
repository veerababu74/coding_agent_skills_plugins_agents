import textwrap
from pathlib import Path

import pytest
from ai_check import check_paths, check_source, main
from conftest import run_hook
from design_check import DesignConfig


def codes(source: str, name: str = "service.py", config: DesignConfig | None = None) -> list[str]:
    findings = check_source(textwrap.dedent(source), Path(name), config)
    return [finding.code for finding in findings]


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("import anthropic\nc = anthropic.Anthropic()\n", ["PCA101"]),
        ("from openai import OpenAI\nc = OpenAI(api_key=k)\n", ["PCA101"]),
        ("import anthropic\nc = anthropic.Anthropic(timeout=30.0)\n", []),
        ("import anthropic\nc = anthropic.AsyncAnthropic(**options)\n", []),
    ],
)
def test_client_timeout(source: str, expected: list[str]) -> None:
    assert codes(source) == expected


def test_model_ids_only_in_composition_roots() -> None:
    source = 'MODEL = "claude-opus-5-5"\nOTHER = "gpt-5.1-mini"\nNAME = "claude"\n'
    assert codes(source) == ["PCA102", "PCA102"]
    assert codes(source, "config.py") == []
    assert codes(source, "bootstrap.py") == []


def test_model_ids_in_prose_are_fine() -> None:
    assert codes('"""Uses claude-opus-5-5 by default."""\nx = "see claude-opus-5-5 docs"\n') == []


@pytest.mark.parametrize(
    "loop",
    [
        "while True:\n        r = client.messages.create(model=m, messages=msgs)",
        'while r.stop_reason == "tool_use":\n        r = client.messages.create(messages=msgs)',
        "while True:\n        out = chain.invoke(state)",
    ],
)
def test_unbounded_agent_loops(loop: str) -> None:
    assert codes(f"def run(client, m, msgs, r, chain, state):\n    {loop}\n") == ["PCA103"]


def test_bounded_loops_and_unrelated_while_true_are_fine() -> None:
    bounded = (
        "def run(c, msgs):\n    for _ in range(8):\n        c.messages.create(messages=msgs)\n"
    )
    queue = (
        "def drain(q):\n    while True:\n        item = q.get()\n"
        "        if item is None:\n            return\n"
    )
    assert codes(bounded) == []
    assert codes(queue) == []


@pytest.mark.parametrize(
    "call",
    [
        "json.loads(response.content[1].text)",
        "json.loads(completion.choices[0].message.content)",
        "json.loads(resp.output_text)",
    ],
)
def test_json_loads_of_model_text(call: str) -> None:
    assert "PCA104" in codes(
        f"import json\ndef f(response, completion, resp):\n    return {call}\n"
    )


def test_json_loads_of_files_is_fine() -> None:
    source = (
        "import json\ndef f(line, p):\n    return json.loads(line), json.loads(p.read_text())\n"
    )
    assert codes(source) == []


def test_first_block_text() -> None:
    assert codes("def f(r):\n    return r.content[0].text\n") == ["PCA105"]
    assert codes("def f(r):\n    return r.content[1].text, r.content[0]\n") == []


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ('c.messages.create(system=f"Help with {user_question}", messages=m)', ["PCA106"]),
        ('c.messages.create(system="Rules: " + request.body, messages=m)', ["PCA106"]),
        ('c.messages.create(system="Hi {}".format(user_input), messages=m)', ["PCA106"]),
        ('msgs = [{"role": "system", "content": f"Answer {query}"}]', ["PCA106"]),
        ('c.messages.create(system=f"Today is {today}. Tone: {settings.tone}", messages=m)', []),
        ('msgs = [{"role": "user", "content": f"Answer {query}"}]', []),
        ("c.messages.create(system=SYSTEM_PROMPT, messages=m)", []),
    ],
)
def test_user_input_in_system_prompt(source: str, expected: list[str]) -> None:
    assert codes(source) == expected


def test_manual_retry_loop() -> None:
    source = """
        import time
        def call(client):
            for attempt in range(5):
                try:
                    return client.messages.create(messages=[])
                except Exception:
                    time.sleep(2 ** attempt)
    """
    assert codes(source) == ["PCA107"]


def test_ignore_comment_and_disable() -> None:
    assert codes('M = "claude-opus-5-5"  # ai: ignore[PCA102] fixture\n') == []
    assert codes('M = "claude-opus-5-5"\n', config=DesignConfig(disable=("PCA102",))) == []


def test_syntax_errors_are_ignored() -> None:
    assert codes("def broken(:\n") == []


def test_check_paths_skips_tests_and_cli_exit_codes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "pyproject.toml").write_text("[tool.pycraft.ai]\ndisable = []\n")
    (tmp_path / "app.py").write_text("import anthropic\nc = anthropic.Anthropic()\n")
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_app.py").write_text("import anthropic\nc = anthropic.Anthropic()\n")
    assert [f.code for f in check_paths([tmp_path])] == ["PCA101"]
    assert main([str(tmp_path), "--format", "github"]) == 1
    assert "::warning" in capsys.readouterr().out
    (tmp_path / "app.py").write_text("x = 1\n")
    assert main([str(tmp_path)]) == 0


def test_ai_gate_reports_and_skips_tests(tmp_path: Path) -> None:
    target = tmp_path / "llm.py"
    target.write_text("def f(r):\n    return r.content[0].text\n")
    (tmp_path / "tests").mkdir()
    test_file = tmp_path / "tests" / "test_llm.py"
    test_file.write_text(target.read_text())

    def event(path: Path) -> dict[str, object]:
        return {"tool_input": {"file_path": str(path)}, "cwd": str(path.parent)}

    flagged = run_hook("ai_gate.py", event(target))
    assert flagged.code == 2
    assert "PCA105" in flagged.stderr
    assert run_hook("ai_gate.py", event(test_file)).code == 0


@pytest.mark.parametrize(
    ("value", "is_model"),
    [
        ("claude-opus-5-5", True),
        ("gpt-5.1-mini", True),
        ("o3-mini", True),
        ("mistral-large-latest", True),
        ("llama-index", False),
        ("claude-agent-sdk", False),
        ("gpt-researcher", False),
    ],
)
def test_model_ids_are_not_package_names(value: str, *, is_model: bool) -> None:
    assert (codes(f'X = "{value}"\n') == ["PCA102"]) is is_model

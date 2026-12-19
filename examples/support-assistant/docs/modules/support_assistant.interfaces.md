# `support_assistant.interfaces`

<!-- Sections between pycraft:begin/end markers are generated from the code: refresh them with `module_docs.py outline`. Edit everything else by hand. -->

## Overview

Entry points that call the use cases built by `bootstrap`. This package
holds the command-line interface (`cli.py`); the HTTP API is the
`interfaces.api` subpackage.

The CLI has three commands: `ask` (one RAG answer with sources), `agent`
(one agent run; side-effect tools ask for confirmation on the terminal
through `ConsoleApprover`) and `eval` (the golden dataset with a pass-rate
gate). `main` accepts `argv`, a container and an output stream, so tests
run it without a process or network.

<!-- pycraft:begin modules -->
| Module | Purpose |
|---|---|
| `__init__.py` | Entry points (CLI and HTTP API) that call the use cases built by bootstrap. |
| `cli.py` | Command line: ``support-assistant ask\|agent\|eval``. |
<!-- pycraft:end modules -->

## Public API

<!-- pycraft:begin class-diagram -->
```mermaid
classDiagram
    direction LR
    class ConsoleApprover {
        +approve(call) bool
    }
    Approver <|.. ConsoleApprover
```
<!-- pycraft:end class-diagram -->

<!-- pycraft:begin api -->
### `ConsoleApprover`

*class* in `cli.py`

Asks the operator before a tool with side effects runs.

**Create:** `ConsoleApprover(ask: Callable[[str], str] = input)`

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `approve` | method | `approve(call: ToolCall) -> bool` | Approve on an explicit ``y``. |

### Functions

| Function | Module | Signature | What it does |
|---|---|---|---|
| `ask` | `cli.py` | `ask(args: argparse.Namespace, container: Container, out: TextIO) -> int` | Answer one question with citations. |
| `agent` | `cli.py` | `agent(args: argparse.Namespace, container: Container, out: TextIO) -> int` | Run the bounded agent on one task. |
| `evaluate` | `cli.py` | `evaluate(args: argparse.Namespace, container: Container, out: TextIO) -> int` | Run the golden dataset; exit 1 when a pass rate is below the threshold. |
| `write_report` | `cli.py` | `write_report(report: EvalReport, out: TextIO) -> None` | Pass rates, then each failure with its reason. |
| `build_parser` | `cli.py` | `build_parser() -> argparse.ArgumentParser` | Argument parser with one sub-command per use case. |
| `main` | `cli.py` | `main(argv: Sequence[str] \| None = None, container: Container \| None = None, out: TextIO \| None = None) -> int` | Entry point; tests pass ``argv``, a container and an output buffer. |
<!-- pycraft:end api -->

## How it works

```mermaid
flowchart TD
    argv(["support-assistant COMMAND ..."]) --> parse["build_parser()"]
    parse --> boot{"container passed in?"}
    boot -- no --> make["Settings.from_env(), configure_observability(), build_container()"]
    boot -- yes --> run
    make --> run{"COMMANDS[command]"}
    run -- ask --> ask["ask(): AnswerQuestion.execute, print answer and sources"]
    run -- agent --> agent["agent(): container.agent(ConsoleApprover()).run(task)"]
    run -- eval --> evaluate["evaluate(): EvalRunner, write_report, exit 0 or 1"]
    ask --> flush(["Telemetry.shutdown() flushes spans"])
    agent --> flush
    evaluate --> flush
```

### Scenarios

**Agent asks before opening a ticket.**

```mermaid
sequenceDiagram
    actor User
    participant CLI as cli.agent
    participant Agent as SupportAgent
    participant Approver as ConsoleApprover
    User->>CLI: support-assistant agent "please get me a human"
    CLI->>Agent: run(task)
    Agent->>Approver: approve(open_support_ticket call)
    Approver->>User: Allow open_support_ticket? [y/N]
    alt user types y
        User-->>Approver: y
        Approver-->>Agent: true, ticket opened
    else anything else
        User-->>Approver: n
        Approver-->>Agent: false, model told it was not approved
    end
    Agent-->>CLI: AgentResult
    CLI-->>User: text and status
```

## Connections


<!-- pycraft:begin connections -->
**Depends on:** `support_assistant`, `support_assistant.domain`, `support_assistant.evaluation`

**Used by:** no other package (entry point)

**Third-party libraries:** none

```mermaid
flowchart LR
    support_assistant_interfaces["support_assistant.interfaces"]:::current
    support_assistant_interfaces --> support_assistant["support_assistant"]
    support_assistant_interfaces --> support_assistant_domain["support_assistant.domain"]
    support_assistant_interfaces --> support_assistant_evaluation["support_assistant.evaluation"]
    classDef current stroke-width:3px
```
<!-- pycraft:end connections -->

## Examples

```python
import io

from support_assistant.bootstrap import build_container
from support_assistant.config import Settings
from support_assistant.interfaces.cli import main

out = io.StringIO()
code = main(["ask", "How long does a refund take?"], build_container(Settings()), out)
print(code)  # 0
print(out.getvalue().splitlines()[0])  # the answer, then its sources
```

From a shell: `uv run support-assistant ask "How long does a refund take?"`.

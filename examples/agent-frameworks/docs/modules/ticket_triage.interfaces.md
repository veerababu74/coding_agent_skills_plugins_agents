# `ticket_triage.interfaces`

<!-- Sections between pycraft:begin/end markers are generated from the code: refresh them with `module_docs.py outline`. Edit everything else by hand. -->

## Overview

The command line. `ticket-triage` reads settings from the environment, builds
the use case through `bootstrap`, triages one ticket and prints the result as
JSON. Invalid settings or an empty ticket exit with code 2 and a message on
stderr; it never prints a stack trace for user errors.

<!-- pycraft:begin modules -->
| Module | Purpose |
|---|---|
| `__init__.py` | Entry points: the command line. |
| `cli.py` | ``ticket-triage``: triage one ticket from the command line and print JSON. |
<!-- pycraft:end modules -->

## Public API

<!-- pycraft:begin class-diagram -->
This package has no classes; see the functions below.
<!-- pycraft:end class-diagram -->

<!-- pycraft:begin api -->
### Functions

| Function | Module | Signature | What it does |
|---|---|---|---|
| `parse_args` | `cli.py` | `parse_args(argv: Sequence[str] \| None) -> argparse.Namespace` | Command-line options. |
| `main` | `cli.py` | `main(argv: Sequence[str] \| None = None) -> int` | Run the use case once; settings come from ``TRIAGE_*`` variables. |
<!-- pycraft:end api -->

## How it works

```mermaid
flowchart TD
    argv(["ticket-triage --subject ... --body ..."]) --> parse["parse_args"]
    parse --> build{"Settings() and Ticket(...) valid?"}
    build -- no --> usage(["stderr message, exit 2"])
    build -- yes --> run["asyncio.run(build_use_case(settings)(ticket))"]
    run --> out(["JSON on stdout, exit 0"])
```

### Scenarios

```mermaid
sequenceDiagram
    actor User
    participant CLI
    participant UseCase as TriageTicket
    User->>CLI: ticket-triage --subject "Charged twice"
    CLI->>UseCase: await use_case(ticket)
    UseCase-->>CLI: Triage
    CLI-->>User: JSON, exit 0
```

## Connections


<!-- pycraft:begin connections -->
**Depends on:** `ticket_triage`, `ticket_triage.domain`

**Used by:** no other package (entry point)

**Third-party libraries:** `pydantic`

```mermaid
flowchart LR
    ticket_triage_interfaces["ticket_triage.interfaces"]:::current
    ticket_triage_interfaces --> ticket_triage["ticket_triage"]
    ticket_triage_interfaces --> ticket_triage_domain["ticket_triage.domain"]
    classDef current stroke-width:3px
```
<!-- pycraft:end connections -->

## Examples

```bash
uv run ticket-triage --subject "Charged twice" --body "Order AB-1234 was charged twice"
TRIAGE_BACKEND=langgraph uv run ticket-triage --subject "Parcel late" --body "..."
```

```python
from ticket_triage.interfaces.cli import main

print(
    main(["--subject", "Where is my parcel?", "--body", "tracking is stuck"])
)  # prints JSON, then 0
```

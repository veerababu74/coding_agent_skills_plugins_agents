# `ticket_triage.application`

<!-- Sections between pycraft:begin/end markers are generated from the code: refresh them with `module_docs.py outline`. Edit everything else by hand. -->

## Overview

The use case and the prompt, independent of any framework (an import
contract forbids LangChain, LangGraph, ADK and Pydantic here).

* `triage_ticket.py`: `TriageTicket` gives the primary triager a deadline
  (`asyncio.timeout`), falls back to the second triager on
  `TriageUnavailableError` or timeout, and applies the review policy: urgent
  tickets always need a person. Unexpected errors (bugs) are not caught.
* `prompts.py`: the system prompt and the ticket template, shared by all three
  frameworks, with `PROMPT_VERSION` for trace metadata. The ticket is fenced in
  tags so the model treats it as data, not instructions.

<!-- pycraft:begin modules -->
| Module | Purpose |
|---|---|
| `__init__.py` | Use cases and prompts. Depends only on the domain. |
| `prompts.py` | Prompts, versioned and kept out of adapter code so every framework uses the same text. |
| `triage_ticket.py` | The triage use case: primary triager with a deadline, fallback, review policy. |
<!-- pycraft:end modules -->

## Public API

<!-- pycraft:begin class-diagram -->
```mermaid
classDiagram
    direction LR
    class TriageTicket {
    }
    TriageTicket --> Triager : fallback
    TriageTicket --> Triager : primary
```
<!-- pycraft:end class-diagram -->

<!-- pycraft:begin api -->
### `TriageTicket`

*class* in `triage_ticket.py`

Triage one ticket; never fails because one model or framework is down.

**Create:** `TriageTicket(primary: Triager, fallback: Triager, *, timeout_seconds: float)`

### Functions

| Function | Module | Signature | What it does |
|---|---|---|---|
| `render_ticket` | `prompts.py` | `render_ticket(subject: str, body: str) -> str` | The user message: the ticket fenced so the model treats it as data. |
| `apply_review_policy` | `triage_ticket.py` | `apply_review_policy(triage: Triage) -> Triage` | Urgent tickets need a person; anything already reviewed keeps its status. |
<!-- pycraft:end api -->

## How it works

```mermaid
flowchart TD
    start(["TriageTicket(ticket)"]) --> primary["primary.triage(ticket) under asyncio.timeout"]
    primary -- Triage --> policy
    primary -- "TriageUnavailableError or TimeoutError" --> log["log warning with reason"]
    log --> fallback["fallback.triage(ticket)"]
    fallback --> policy{"priority urgent and review automatic?"}
    policy -- yes --> review["review = NEEDS_REVIEW"]
    policy -- no --> keep["keep review status"]
    review --> done(["Triage"])
    keep --> done
    primary -- "any other exception (a bug)" --> raise(["propagates"])
```

### Scenarios

**Happy path.**

```mermaid
sequenceDiagram
    participant Caller
    participant UseCase as TriageTicket
    participant Primary as Primary triager
    Caller->>UseCase: await use_case(ticket)
    UseCase->>Primary: triage(ticket)
    Primary-->>UseCase: Triage high
    UseCase-->>Caller: Triage, review automatic
```

**Model down or too slow: fallback.**

```mermaid
sequenceDiagram
    participant Caller
    participant UseCase as TriageTicket
    participant Primary as Primary triager
    participant Fallback as KeywordTriager
    Caller->>UseCase: await use_case(ticket)
    UseCase->>Primary: triage(ticket)
    Primary-->>UseCase: TriageUnavailableError, or the deadline passes
    UseCase->>Fallback: triage(ticket)
    Fallback-->>UseCase: Triage decided_by rules
    UseCase-->>Caller: Triage
```

**Urgent ticket.** Whatever triager answered, `apply_review_policy` sets
`NEEDS_REVIEW` unless a person already approved or rejected it.

## Connections


<!-- pycraft:begin connections -->
**Depends on:** `ticket_triage.domain`

**Used by:** `ticket_triage`, `ticket_triage.infrastructure`

**Third-party libraries:** none

```mermaid
flowchart LR
    ticket_triage_application["ticket_triage.application"]:::current
    ticket_triage_application --> ticket_triage_domain["ticket_triage.domain"]
    ticket_triage["ticket_triage"] --> ticket_triage_application
    ticket_triage_infrastructure["ticket_triage.infrastructure"] --> ticket_triage_application
    classDef current stroke-width:3px
```
<!-- pycraft:end connections -->

## Examples

A primary triager that is down, and the fallback answering:

```python
import asyncio

from ticket_triage.application.triage_ticket import TriageTicket
from ticket_triage.domain.errors import TriageUnavailableError
from ticket_triage.domain.models import Ticket, TicketId, Triage
from ticket_triage.infrastructure.rules import KeywordTriager


class DownTriager:
    async def triage(self, ticket: Ticket) -> Triage:
        raise TriageUnavailableError("model unavailable")


use_case = TriageTicket(DownTriager(), KeywordTriager(), timeout_seconds=5)
ticket = Ticket(TicketId("T-1"), "c-1", "Hacked", "my account was hacked")
result = asyncio.run(use_case(ticket))
print(result.decided_by, result.priority, result.review)  # rules urgent needs_review
```

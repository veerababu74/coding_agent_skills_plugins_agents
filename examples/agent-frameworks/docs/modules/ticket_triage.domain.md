# `ticket_triage.domain`

<!-- Sections between pycraft:begin/end markers are generated from the code: refresh them with `module_docs.py outline`. Edit everything else by hand. -->

## Overview

The vocabulary of triage, in plain Python: no framework and no Pydantic, so it
never changes when a framework does.

* `models.py`: `Ticket` (input), `Triage` (decision), and the enums
  `Category`, `Priority`, `ReviewStatus`. Frozen dataclasses: values, not
  records.
* `ports.py`: `Triager`, the async port every framework adapter implements,
  and `OrderLookup`, the port agents use as a tool.
* `errors.py`: `TriageUnavailableError`. Adapters translate every framework or
  provider error into it; the use case answers it with the fallback.

<!-- pycraft:begin modules -->
| Module | Purpose |
|---|---|
| `__init__.py` | Business vocabulary and ports. Pure Python: no framework, no Pydantic. |
| `errors.py` | Errors the use case understands. Adapters translate framework errors into these. |
| `models.py` | Tickets and triage results: immutable values the rest of the code passes around. |
| `ports.py` | Ports: what the use case needs, written as Protocols the adapters implement. |
<!-- pycraft:end modules -->

## Public API

<!-- pycraft:begin class-diagram -->
```mermaid
classDiagram
    direction LR
    class TriageError {
        <<exception>>
    }
    class TriageUnavailableError {
        <<exception>>
    }
    class Category {
        <<enumeration>>
        +BILLING
        +SHIPPING
        +TECHNICAL
        +ACCOUNT
        +OTHER
    }
    class Priority {
        <<enumeration>>
        +LOW
        +NORMAL
        +HIGH
        +URGENT
    }
    class ReviewStatus {
        <<enumeration>>
        +AUTOMATIC
        +NEEDS_REVIEW
        +APPROVED
        +REJECTED
    }
    class Ticket {
        <<dataclass>>
        +id: TicketId
        +customer_id: str
        +subject: str
        +body: str
    }
    class Triage {
        <<dataclass>>
        +ticket_id: TicketId
        +category: Category
        +priority: Priority
        +summary: str
        +order_id: str
        +review: ReviewStatus
        +decided_by: str
        +with_review(review)
    }
    class Triager {
        <<interface>>
        +triage(ticket) Triage
    }
    class OrderLookup {
        <<interface>>
        +status(order_id) str
    }
    OrderLookup <|.. InMemoryOrderLookup
    Triage --> Category : category
    Triage --> Priority : priority
    Triage --> ReviewStatus : review
    TriageError <|-- TriageUnavailableError
    Triager <|.. AdkTriager
    Triager <|.. KeywordTriager
    Triager <|.. LangChainTriager
    Triager <|.. LangGraphTriager
```
<!-- pycraft:end class-diagram -->

<!-- pycraft:begin api -->
### `TriageError`

*exception* in `errors.py` · bases: `Exception`

Base class for triage errors.

**Create:** `TriageError()`

### `TriageUnavailableError`

*exception* in `errors.py` · bases: `TriageError`

The triager could not answer: model down, limit reached, or invalid output.

**Create:** `TriageUnavailableError()`

### `Category`

*enum* in `models.py` · bases: `StrEnum`

Which team owns the ticket.

**Values:** `BILLING`, `SHIPPING`, `TECHNICAL`, `ACCOUNT`, `OTHER`

### `Priority`

*enum* in `models.py` · bases: `StrEnum`

How fast the owning team must answer.

**Values:** `LOW`, `NORMAL`, `HIGH`, `URGENT`

### `ReviewStatus`

*enum* in `models.py` · bases: `StrEnum`

Whether a person has to confirm the triage before it is acted on.

**Values:** `AUTOMATIC`, `NEEDS_REVIEW`, `APPROVED`, `REJECTED`

### `Ticket`

*dataclass* in `models.py`

A customer's support request.

**Create:** `Ticket(id: TicketId, customer_id: str, subject: str, body: str)`

### `Triage`

*dataclass* in `models.py`

The routing decision for one ticket.

**Create:** `Triage(ticket_id: TicketId, category: Category, priority: Priority, summary: str, order_id: str | None = None, review: ReviewStatus = ReviewStatus.AUTOMATIC, decided_by: str = 'unknown')`

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `with_review` | method | `with_review(review: ReviewStatus) -> 'Triage'` | Return a copy with a new review status. |

### `Triager`

*Protocol (port)* in `ports.py` · bases: `Protocol`

Decides category and priority for a ticket.

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `triage` | async method | `triage(ticket: Ticket) -> Triage` | Return a triage, or raise ``TriageUnavailableError``. |

### `OrderLookup`

*Protocol (port)* in `ports.py` · bases: `Protocol`

Read access to the order system, offered to agents as a tool.

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `status` | method | `status(order_id: str) -> str \| None` | Return the order status, or ``None`` for an unknown order. |
<!-- pycraft:end api -->

## How it works

A `Ticket` goes into any `Triager` and a `Triage` comes out. The review status
starts `AUTOMATIC` and changes only through `with_review`, which returns a
new value.

```mermaid
flowchart LR
    ticket(["Ticket: id, customer_id, subject, body"]) --> port["Triager.triage()"]
    port --> triage(["Triage: category, priority, summary, order_id, review, decided_by"])
    port -- cannot answer --> error["TriageUnavailableError"]
    triage --> review["with_review(status): a new Triage"]
```

### Scenarios

**Invalid ticket.** A ticket with neither subject nor body raises
`ValueError` at construction; nothing downstream sees it.

```mermaid
sequenceDiagram
    participant Caller
    participant Ticket
    Caller->>Ticket: Ticket(id, customer, "", "")
    Ticket-->>Caller: ValueError: a ticket needs a subject or a body
```

## Connections


<!-- pycraft:begin connections -->
**Depends on:** nothing else in this project

**Used by:** `ticket_triage`, `ticket_triage.application`, `ticket_triage.infrastructure`, `ticket_triage.interfaces`

**Third-party libraries:** none

```mermaid
flowchart LR
    ticket_triage_domain["ticket_triage.domain"]:::current
    ticket_triage["ticket_triage"] --> ticket_triage_domain
    ticket_triage_application["ticket_triage.application"] --> ticket_triage_domain
    ticket_triage_infrastructure["ticket_triage.infrastructure"] --> ticket_triage_domain
    ticket_triage_interfaces["ticket_triage.interfaces"] --> ticket_triage_domain
    classDef current stroke-width:3px
```
<!-- pycraft:end connections -->

## Examples

```python
from ticket_triage.domain.models import (
    Category,
    Priority,
    ReviewStatus,
    Ticket,
    TicketId,
    Triage,
)

triage = Triage(TicketId("T-1"), Category.BILLING, Priority.URGENT, "Charged twice")
print(triage.with_review(ReviewStatus.NEEDS_REVIEW).review)  # needs_review
print(triage.review)  # automatic

try:
    Ticket(TicketId("T-2"), "c-1", "", "")
except ValueError as exc:
    print(exc)  # a ticket needs a subject or a body
```

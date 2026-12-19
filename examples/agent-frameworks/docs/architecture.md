# Architecture

<!-- Sections between pycraft:begin/end markers are generated from the code: refresh them with `module_docs.py outline`. Edit everything else by hand. -->

## Overview

Ticket triage decides the category and priority of a support ticket. It
exists to show the **production way to use agent frameworks**: the same use
case runs on LangChain, LangGraph or Google ADK, each behind one port, with
Pydantic v2 as the structured-output contract and a rules fallback that keeps
the service answering when every model is down.

Rules this example follows:

1. **Frameworks are adapters.** The domain and the use case import no
   framework (import contract). Switching framework is a setting.
2. **One output contract.** `TriageOutput` (Pydantic) is the schema for all
   three frameworks; model output is validated at the boundary.
3. **Failure is expected.** Timeouts, retries on transient errors only, a
   fallback model, then a deterministic fallback triager. Hard limits on
   model and tool calls.
4. **People decide the risky cases.** Urgent tickets need review; LangGraph
   shows a real pause-and-resume with a checkpointer.
5. **Testable offline.** Every adapter is tested with fake models through the
   real framework code, so a framework upgrade that breaks behaviour fails CI.

## Components

Layers point inward: interfaces, then bootstrap, then infrastructure, then
application, then domain.

<!-- pycraft:begin components -->
| Package | Purpose | Page |
|---|---|---|
| `ticket_triage` | Ticket triage: one use case, three agent frameworks (LangChain, LangGraph, Google ADK). | [ticket_triage](modules/ticket_triage.md) |
| `ticket_triage.application` | Use cases and prompts. Depends only on the domain. | [ticket_triage.application](modules/ticket_triage.application.md) |
| `ticket_triage.domain` | Business vocabulary and ports. Pure Python: no framework, no Pydantic. | [ticket_triage.domain](modules/ticket_triage.domain.md) |
| `ticket_triage.infrastructure` | Adapters: one per agent framework, plus the rules fallback and the order system. | [ticket_triage.infrastructure](modules/ticket_triage.infrastructure.md) |
| `ticket_triage.interfaces` | Entry points: the command line. | [ticket_triage.interfaces](modules/ticket_triage.interfaces.md) |

```mermaid
flowchart TD
    ticket_triage["ticket_triage"]
    ticket_triage_application["ticket_triage.application"]
    ticket_triage_domain["ticket_triage.domain"]
    ticket_triage_infrastructure["ticket_triage.infrastructure"]
    ticket_triage_interfaces["ticket_triage.interfaces"]
    ticket_triage --> ticket_triage_application
    ticket_triage --> ticket_triage_domain
    ticket_triage --> ticket_triage_infrastructure
    ticket_triage_application --> ticket_triage_domain
    ticket_triage_infrastructure --> ticket_triage_application
    ticket_triage_infrastructure --> ticket_triage_domain
    ticket_triage_interfaces --> ticket_triage
    ticket_triage_interfaces --> ticket_triage_domain
```
<!-- pycraft:end components -->

## Scenarios

### Happy path (LangChain backend)

```mermaid
sequenceDiagram
    actor User
    participant CLI
    participant UseCase as TriageTicket
    participant Adapter as LangChainTriager
    participant Model
    User->>CLI: ticket-triage --subject ... --body ...
    CLI->>UseCase: await use_case(ticket)
    UseCase->>Adapter: triage(ticket) with deadline
    Adapter->>Model: prompt + ticket, tools
    Model-->>Adapter: TriageOutput
    Adapter-->>UseCase: Triage
    UseCase-->>CLI: Triage after review policy
    CLI-->>User: JSON
```

### Every model unavailable

```mermaid
sequenceDiagram
    participant UseCase as TriageTicket
    participant Adapter as Framework adapter
    participant Rules as KeywordTriager
    UseCase->>Adapter: triage(ticket)
    Adapter-->>UseCase: TriageUnavailableError after retries and fallback model
    UseCase->>Rules: triage(ticket)
    Rules-->>UseCase: Triage decided_by rules
```

### Urgent ticket (LangGraph backend)

```mermaid
sequenceDiagram
    participant UseCase as TriageTicket
    participant Adapter as LangGraphTriager
    actor Reviewer
    UseCase->>Adapter: triage(ticket)
    Adapter-->>UseCase: Triage needs_review, state saved
    Reviewer->>Adapter: resume(ticket, approved=True)
    Adapter-->>Reviewer: Triage approved
```

### Invalid input

An empty ticket or a bad `TRIAGE_*` value is rejected before any model call:
the CLI exits with code 2 and a message.

# `support_assistant.interfaces.api`

<!-- Sections between pycraft:begin/end markers are generated from the code: refresh them with `module_docs.py outline`. Edit everything else by hand. -->

## Overview

The HTTP interface (FastAPI). `create_app` is an application factory that
takes an optional container, so tests use the offline model.

| Method and path | Does | Responses |
|---|---|---|
| `POST /v1/answers` | `AnswerQuestion.execute(question, tenant)` | 200 `AnswerOut`; 422 invalid body; 502 permanent LLM error |
| `GET /health` | liveness, never calls the model | 200 |

`AnswerOut.status` tells the client how to present the answer: show it
(`answered`), show it with a "may be cut short" note (`truncated`), offer
human help (`no_context`, `refused`), or show the passages (`degraded`).
The tenant comes from `current_tenant()`, never from the request body:
replace it with your authentication.

<!-- pycraft:begin modules -->
| Module | Purpose |
|---|---|
| `__init__.py` | HTTP interface (FastAPI): request/response schemas and routes; no business rules. |
| `app.py` | FastAPI application factory. |
| `main.py` | Process entry point for the HTTP API: ``support-assistant-api``. |
| `schemas.py` | HTTP request and response bodies. |
<!-- pycraft:end modules -->

## Public API

<!-- pycraft:begin class-diagram -->
```mermaid
classDiagram
    direction LR
    class AskRequest {
        +question: str
    }
    class CitationOut {
        +document_id: str
        +chunk_id: str
        +title: str
    }
    class AnswerOut {
        +answer: str
        +status: AnswerStatus
        +citations: list~CitationOut~
        +model: str
        +fallback_used: bool
        +from_domain(answer)
    }
    AnswerOut --> AnswerStatus : status
    AnswerOut --> CitationOut : citations
```
<!-- pycraft:end class-diagram -->

<!-- pycraft:begin api -->
### `AskRequest`

*data model* in `schemas.py` · bases: `BaseModel`

A question for the assistant.

**Create:** `AskRequest(question: str = Field(min_length=1, max_lengt…)`

### `CitationOut`

*data model* in `schemas.py` · bases: `BaseModel`

A source the answer used.

**Create:** `CitationOut(document_id: str, chunk_id: str, title: str)`

### `AnswerOut`

*data model* in `schemas.py` · bases: `BaseModel`

The assistant's answer. ``status`` tells clients how to present it.

**Create:** `AnswerOut(answer: str, status: AnswerStatus, citations: list[CitationOut], model: str | None, fallback_used: bool)`

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `from_domain` | classmethod | `from_domain(answer: Answer) -> 'AnswerOut'` | Map the domain answer to the response body. |

### Functions

| Function | Module | Signature | What it does |
|---|---|---|---|
| `answer_use_case` | `app.py` | `answer_use_case(request: Request) -> AnswerQuestion` | The container's ``AnswerQuestion``. |
| `current_tenant` | `app.py` | `current_tenant() -> str` | Tenant of the caller. Replace with your auth: never trust a tenant from the body. |
| `llm_misconfigured` | `app.py` | `llm_misconfigured(_: Request, exc: Exception) -> JSONResponse` | A permanent LLM error is our bug or config, not the user's: 502, no details leaked. |
| `create_app` | `app.py` | `create_app(container: Container \| None = None) -> FastAPI` | Build an isolated app; tests pass their own container. |
| `serve` | `main.py` | `serve(host: str = DEFAULT_HOST, port: int = DEFAULT_PORT) -> None` | Configure logging and telemetry, build the app and run it. |
<!-- pycraft:end api -->

## How it works

```mermaid
flowchart TD
    request(["POST /v1/answers"]) --> schema{"AskRequest valid? 1..2000 chars"}
    schema -- no --> v422(["422 validation error"])
    schema -- yes --> deps["answer_use_case() + current_tenant()"]
    deps --> execute["AnswerQuestion.execute(question, tenant)"]
    execute -- LLMRequestError --> bad(["502 problem+json: Upstream model error"])
    execute --> out["AnswerOut.from_domain(answer)"]
    out --> ok(["200 with status, citations, model, fallback_used"])
```

### Scenarios

**Normal and degraded answers look the same to HTTP.** Both return 200;
only `status` differs, so clients don't treat a busy model as an outage.

```mermaid
sequenceDiagram
    actor Client
    participant API as POST /v1/answers
    participant UC as AnswerQuestion
    Client->>API: {"question": "How long does a refund take?"}
    API->>UC: execute(question, "public")
    alt model answered
        UC-->>API: Answer(status=answered)
    else every model unavailable
        UC-->>API: Answer(status=degraded, passages)
    end
    API-->>Client: 200 AnswerOut
```

**Misconfiguration.** A wrong API key or invalid request to the provider is
our bug, not the user's: the handler returns 502 without details, and the
error is visible in logs and traces.

## Connections


<!-- pycraft:begin connections -->
**Depends on:** `support_assistant`, `support_assistant.application`, `support_assistant.domain`

**Used by:** no other package (entry point)

**Third-party libraries:** `fastapi`, `pydantic`, `uvicorn`

```mermaid
flowchart LR
    support_assistant_interfaces_api["support_assistant.interfaces.api"]:::current
    support_assistant_interfaces_api --> support_assistant["support_assistant"]
    support_assistant_interfaces_api --> support_assistant_application["support_assistant.application"]
    support_assistant_interfaces_api --> support_assistant_domain["support_assistant.domain"]
    classDef current stroke-width:3px
```
<!-- pycraft:end connections -->

## Examples

```python
from fastapi.testclient import TestClient

from support_assistant.bootstrap import build_container
from support_assistant.config import Settings
from support_assistant.interfaces.api.app import create_app

client = TestClient(create_app(build_container(Settings())))
reply = client.post("/v1/answers", json={"question": "How long does a refund take?"})
body = reply.json()
print(reply.status_code, body["status"])  # 200 answered
print(body["citations"][0]["document_id"])  # refunds
print(client.post("/v1/answers", json={"question": ""}).status_code)  # 422
```

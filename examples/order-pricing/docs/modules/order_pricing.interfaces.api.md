# `order_pricing.interfaces.api`

<!-- Sections between pycraft:begin/end markers are generated from the code: refresh them with `module_docs.py outline`. Edit everything else by hand. -->

## Overview

The HTTP interface, built with FastAPI. It translates HTTP to use-case calls
and results to JSON, and it is the only place that knows about HTTP status
codes.

- `create_app` is an **application factory**: each call builds an isolated
  app with its own container, so tests run in parallel without shared state.
- `schemas.py` holds the request and response models (Pydantic). Input
  models forbid unknown fields; `OrderCreate.to_command()` converts to the
  framework-free `PlaceOrderCommand`, and `OrderOut.from_domain()` converts
  back.
- `errors.py` is the single mapping from exceptions to RFC 9457 problem
  details: `OrderNotFoundError` becomes 404, other `DomainError`s 422,
  request validation 422 with per-field errors, anything else 500 without
  internal details.
- `middleware.py` assigns each request an id (reusing a sane
  `X-Request-ID` header), binds it to every log line, writes one access log
  line, and turns unhandled exceptions into a 500 problem response.
- `dependencies.py` hands route handlers their use cases from the app's
  container through FastAPI's `Depends`.

<!-- pycraft:begin modules -->
| Module | Purpose |
|---|---|
| `__init__.py` | HTTP interface (FastAPI). Translates HTTP <-> use cases; holds no business rules. |
| `app.py` | FastAPI application factory. |
| `dependencies.py` | FastAPI dependency providers. Tests override these instead of patching modules. |
| `errors.py` | Single place that maps errors to HTTP problem-details responses (RFC 9457). |
| `main.py` | Process entry point for the HTTP API: ``order-pricing-api``. |
| `middleware.py` | Request context middleware: request id, access log, last-resort error handling. |
| `schemas.py` | Request/response contracts. Separate from domain models so the API can evolve safely. |
<!-- pycraft:end modules -->

## Public API

<!-- pycraft:begin class-diagram -->
```mermaid
classDiagram
    direction LR
    class OrderLineIn {
    }
    class DiscountIn {
    }
    class OrderCreate {
        +to_command() PlaceOrderCommand
    }
    class OrderLineOut {
        +sku: str
        +unit_price: Decimal
        +quantity: int
        +subtotal: Decimal
    }
    class OrderOut {
        +id: str
        +customer_id: str
        +placed_at: datetime
        +lines: list~OrderLineOut~
        +discount_name: str
        +subtotal: Decimal
        +discount: Decimal
        +total: Decimal
        +from_domain(order) Self
    }
    class OrderPage {
        +items: list~OrderOut~
        +limit: int
        +offset: int
        +next_offset: int
        +from_page(page) Self
    }
    class FieldError {
        +field: str
        +message: str
    }
    class Problem {
        +type: str
        +title: str
        +status: int
        +detail: str
        +instance: str
        +request_id: str
        +errors: list~FieldError~
    }
    OrderCreate --> DiscountIn : discount
    OrderCreate --> OrderLineIn : lines
    OrderOut --> OrderLineOut : lines
    OrderPage --> OrderOut : items
    Problem --> FieldError : errors
```
<!-- pycraft:end class-diagram -->

<!-- pycraft:begin api -->
### `OrderLineIn`

*class* in `schemas.py` · bases: `_InputModel`

One product line in a new order.

**Create:** `OrderLineIn()`

### `DiscountIn`

*class* in `schemas.py` · bases: `_InputModel`

Discount to apply; ``kind`` must be one of the registered discount policies.

**Create:** `DiscountIn()`

### `OrderCreate`

*class* in `schemas.py` · bases: `_InputModel`

Body of ``POST /v1/orders``.

**Create:** `OrderCreate()`

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `to_command` | method | `to_command() -> PlaceOrderCommand` | Translate the HTTP payload into the application's command. |

### `OrderLineOut`

*data model* in `schemas.py` · bases: `BaseModel`

A priced order line.

**Create:** `OrderLineOut(sku: str, unit_price: Decimal, quantity: int, subtotal: Decimal)`

### `OrderOut`

*data model* in `schemas.py` · bases: `BaseModel`

Public representation of an order. Money is serialised as decimal strings.

**Create:** `OrderOut(id: str, customer_id: str, placed_at: datetime, lines: list[OrderLineOut], discount_name: str, subtotal: Decimal, discount: Decimal, total: Decimal)`

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `from_domain` | classmethod | `from_domain(order: Order) -> Self` | Map a domain order to its API representation. |

### `OrderPage`

*data model* in `schemas.py` · bases: `BaseModel`

A page of orders; follow ``next_offset`` until it is ``null``.

**Create:** `OrderPage(items: list[OrderOut], limit: int, offset: int, next_offset: int | None)`

| Member | Kind | Signature | What it does |
|---|---|---|---|
| `from_page` | classmethod | `from_page(page: Page) -> Self` | Map an application page to its API representation. |

### `FieldError`

*data model* in `schemas.py` · bases: `BaseModel`

One failed validation rule.

**Create:** `FieldError(field: str, message: str)`

### `Problem`

*data model* in `schemas.py` · bases: `BaseModel`

RFC 9457 problem details, returned for every error response.

**Create:** `Problem(type: str = Field(examples=['https://erro…, title: str = Field(examples=['Order not fo…, status: int = Field(examples=[404]), detail: str | None = None, instance: str | None = None, request_id: str | None = None, errors: list[FieldError] | None = None)`

### Functions

| Function | Module | Signature | What it does |
|---|---|---|---|
| `create_app` | `app.py` | `create_app(container: Container \| None = None) -> FastAPI` | Build an isolated app instance; tests pass their own container. |
| `get_container` | `dependencies.py` | `get_container(request: Request) -> Container` | Return the container attached to the app by ``create_app``. |
| `get_place_order` | `dependencies.py` | `get_place_order(container: ContainerDep) -> PlaceOrder` | Provide the place-order use case. |
| `get_order_queries` | `dependencies.py` | `get_order_queries(container: ContainerDep) -> OrderQueries` | Provide read-side order queries. |
| `problem_response` | `errors.py` | `problem_response(request: Request, *, status: HTTPStatus, slug: str, detail: str \| None = None, errors: list[FieldError] \| None = None) -> JSONResponse` | Build a problem-details response that carries the current request id. |
| `register_error_handlers` | `errors.py` | `register_error_handlers(app: FastAPI) -> None` | Install all error handlers on ``app``. |
| `serve` | `main.py` | `serve(host: str = DEFAULT_HOST, port: int = DEFAULT_PORT) -> None` | Configure logging, build the app and run it with uvicorn. |
| `request_context_middleware` | `middleware.py` | `request_context_middleware(request: Request, call_next: RequestResponseEndpoint) -> Response` | Bind ``request_id`` to all logs, emit one access log line, echo the id back. |
| `register_middleware` | `middleware.py` | `register_middleware(app: FastAPI) -> None` | Install middleware on ``app``. |
<!-- pycraft:end api -->

## How it works

```mermaid
flowchart TD
    request(["HTTP request"]) --> middleware["request_context_middleware: request id + log context"]
    middleware --> validate{"body and query valid?"}
    validate -- no --> v422["handle_validation_error: 422 with field errors"]
    validate -- yes --> route["route handler (routes package)"]
    route --> usecase["use case from get_place_order / get_order_queries"]
    usecase -- DomainError --> mapped["handle_app_error: 404 or 422 problem+json"]
    usecase -- other AppError --> s500["500 problem+json, logged with traceback"]
    usecase --> ok["response model, e.g. OrderOut"]
    ok --> log["access log line with status and duration"]
    mapped --> log
    v422 --> log
    log --> response(["response with X-Request-ID header"])
```

### Scenarios

**Create an order.**

```mermaid
sequenceDiagram
    actor Client
    participant MW as request_context_middleware
    participant Route as routes.orders.place_order
    participant Schema as OrderCreate
    participant UC as PlaceOrder
    Client->>MW: POST /v1/orders
    MW->>Route: call_next(request) inside log_context(request_id)
    Route->>Schema: to_command()
    Route->>UC: execute(command)
    UC-->>Route: Order
    Route-->>MW: 201 OrderOut + Location header
    MW-->>Client: 201 with X-Request-ID
```

**Validation and business errors.**

```mermaid
sequenceDiagram
    actor Client
    participant API as FastAPI app
    participant Errors as register_error_handlers
    participant UC as PlaceOrder
    Client->>API: POST /v1/orders
    alt body fails schema validation
        API->>Errors: RequestValidationError
        Errors-->>Client: 422 validation-error with errors[field, message]
    else business rule violated
        API->>UC: execute(command)
        UC-->>API: UnknownDiscountError
        API->>Errors: AppError handler
        Errors-->>Client: 422 business-rule-violation
    end
```

**Unexpected failure.**

```mermaid
sequenceDiagram
    actor Client
    participant MW as request_context_middleware
    participant Route as route handler
    Client->>MW: GET /v1/orders
    MW->>Route: call_next(request)
    Route-->>MW: unhandled exception
    MW->>MW: log traceback with request_id
    MW-->>Client: 500 problem+json "internal" (no stack trace leaked)
```

## Connections


<!-- pycraft:begin connections -->
**Depends on:** `order_pricing`, `order_pricing.application`, `order_pricing.domain`, `order_pricing.interfaces.api.routes`

**Used by:** `order_pricing.interfaces.api.routes`

**Third-party libraries:** `fastapi`, `pydantic`, `starlette`, `uvicorn`

```mermaid
flowchart LR
    order_pricing_interfaces_api["order_pricing.interfaces.api"]:::current
    order_pricing_interfaces_api --> order_pricing["order_pricing"]
    order_pricing_interfaces_api --> order_pricing_application["order_pricing.application"]
    order_pricing_interfaces_api --> order_pricing_domain["order_pricing.domain"]
    order_pricing_interfaces_api --> order_pricing_interfaces_api_routes["order_pricing.interfaces.api.routes"]
    order_pricing_interfaces_api_routes["order_pricing.interfaces.api.routes"] --> order_pricing_interfaces_api
    classDef current stroke-width:3px
```
<!-- pycraft:end connections -->

## Examples

```python
from fastapi.testclient import TestClient

from order_pricing.bootstrap import build_container
from order_pricing.config import Settings
from order_pricing.interfaces.api.app import create_app

client = TestClient(create_app(build_container(Settings())))
created = client.post(
    "/v1/orders",
    json={"customer_id": "c-1", "lines": [{"sku": "BOOK", "unit_price": "12.50", "quantity": 2}]},
)
print(created.status_code, created.headers["Location"])  # 201 http://testserver/v1/orders/...

missing = client.get("/v1/orders/nope")
print(missing.status_code)  # 404
print(missing.json()["type"])  # https://errors.order-pricing.example/order-not-found
```

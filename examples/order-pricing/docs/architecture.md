# Architecture

<!-- Sections between pycraft:begin/end markers are generated from the code: refresh them with `module_docs.py outline`. Edit everything else by hand. -->

## Overview

Order pricing is a small service that prices orders (line subtotals minus a
pluggable discount), stores them (memory, a JSON file, or SQL through
SQLAlchemy 2.x and Alembic) and announces each placed order. It shows
SOLID and common design patterns in a layout any developer can extend.

Entry points:

- **HTTP API** (`interfaces.api`): `POST /v1/orders`, `GET /v1/orders/{id}`,
  `GET /v1/orders`, health checks. Errors are RFC 9457 problem details.
- **CLI** (`interfaces.cli`): `order-pricing --customer ... --line SKU:PRICE:QTY`.

Patterns used: Strategy and Factory (discounts), Repository (storage),
Observer (event bus), Composition Root and Dependency Injection
(`bootstrap`), Application Factory (`create_app`), light CQRS (separate
read queries).

## Components

The code is layered. Arrows point from a package to what it imports, and
dependencies only point inwards: `domain` imports nothing from the project,
`application` imports only `domain`, `infrastructure` implements domain
ports, and only `bootstrap` knows every concrete class. `make layers`
(import-linter) fails the build if an import breaks this rule.

```mermaid
flowchart TD
    subgraph interfaces
        api["interfaces.api (FastAPI)"]
        cli["interfaces.cli"]
    end
    bootstrap["bootstrap: composition root"]
    application["application: use cases"]
    infrastructure["infrastructure: adapters"]
    domain["domain: models, discounts, ports, errors"]
    api --> bootstrap
    cli --> bootstrap
    api --> application
    bootstrap --> application
    bootstrap --> infrastructure
    application --> domain
    infrastructure --> domain
```

The full import graph generated from the code:

<!-- pycraft:begin components -->
| Package | Purpose | Page |
|---|---|---|
| `order_pricing` | Reference implementation: order pricing with SOLID and common design patterns. | [order_pricing](modules/order_pricing.md) |
| `order_pricing.application` | Use cases: commands and queries that orchestrate the domain through its ports. | [order_pricing.application](modules/order_pricing.application.md) |
| `order_pricing.domain` | Business rules. Must not import from other layers or any framework. | [order_pricing.domain](modules/order_pricing.domain.md) |
| `order_pricing.infrastructure` | Adapters that implement the domain ports: in-memory repositories, clock, event bus. | [order_pricing.infrastructure](modules/order_pricing.infrastructure.md) |
| `order_pricing.infrastructure.sql` | SQL storage with SQLAlchemy 2.x: tables, engine and session factory, repository. | [order_pricing.infrastructure.sql](modules/order_pricing.infrastructure.sql.md) |
| `order_pricing.interfaces` | Entry points (CLI and HTTP API) that translate input into use-case calls. | [order_pricing.interfaces](modules/order_pricing.interfaces.md) |
| `order_pricing.interfaces.api` | HTTP interface (FastAPI). Translates HTTP <-> use cases; holds no business rules. | [order_pricing.interfaces.api](modules/order_pricing.interfaces.api.md) |
| `order_pricing.interfaces.api.routes` | One router module per resource. | [order_pricing.interfaces.api.routes](modules/order_pricing.interfaces.api.routes.md) |

```mermaid
flowchart TD
    order_pricing["order_pricing"]
    order_pricing_application["order_pricing.application"]
    order_pricing_domain["order_pricing.domain"]
    order_pricing_infrastructure["order_pricing.infrastructure"]
    order_pricing_infrastructure_sql["order_pricing.infrastructure.sql"]
    order_pricing_interfaces["order_pricing.interfaces"]
    order_pricing_interfaces_api["order_pricing.interfaces.api"]
    order_pricing_interfaces_api_routes["order_pricing.interfaces.api.routes"]
    order_pricing --> order_pricing_application
    order_pricing --> order_pricing_domain
    order_pricing --> order_pricing_infrastructure
    order_pricing --> order_pricing_infrastructure_sql
    order_pricing_application --> order_pricing_domain
    order_pricing_infrastructure --> order_pricing_domain
    order_pricing_infrastructure_sql --> order_pricing_domain
    order_pricing_interfaces --> order_pricing
    order_pricing_interfaces --> order_pricing_application
    order_pricing_interfaces --> order_pricing_domain
    order_pricing_interfaces_api --> order_pricing
    order_pricing_interfaces_api --> order_pricing_application
    order_pricing_interfaces_api --> order_pricing_domain
    order_pricing_interfaces_api --> order_pricing_interfaces_api_routes
    order_pricing_interfaces_api_routes --> order_pricing_application
    order_pricing_interfaces_api_routes --> order_pricing_domain
    order_pricing_interfaces_api_routes --> order_pricing_interfaces_api
```
<!-- pycraft:end components -->

## Scenarios

### Place an order (happy path)

```mermaid
sequenceDiagram
    actor Client
    participant MW as middleware
    participant Route as routes.orders
    participant UC as PlaceOrder
    participant Discounts as create_discount_policy
    participant Repo as OrderRepository
    participant Bus as InMemoryEventBus
    participant Audit as log_order_placed
    Client->>MW: POST /v1/orders
    MW->>Route: request with request_id bound to logs
    Route->>UC: execute(PlaceOrderCommand)
    UC->>Discounts: (kind, params)
    Discounts-->>UC: DiscountPolicy
    UC->>UC: price lines, Order.place()
    UC->>Repo: add(order)
    UC->>Bus: publish(OrderPlaced)
    Bus->>Audit: handler(event)
    UC-->>Route: Order
    Route-->>Client: 201 OrderOut, Location, X-Request-ID
```

### Invalid request or broken business rule

```mermaid
sequenceDiagram
    actor Client
    participant API as FastAPI app
    participant UC as PlaceOrder
    participant Errors as error handlers
    Client->>API: POST /v1/orders
    alt JSON fails the schema (missing field, unknown field, bad type)
        API->>Errors: RequestValidationError
        Errors-->>Client: 422 validation-error with per-field errors
    else unknown discount kind or invalid discount params
        API->>UC: execute(command)
        UC-->>Errors: DomainError subclass
        Errors-->>Client: 422 business-rule-violation, detail = safe message
    end
    Note over UC: nothing stored, no event published
```

### Read an order that does not exist

```mermaid
sequenceDiagram
    actor Client
    participant Route as routes.orders.get_order
    participant Q as OrderQueries
    participant Repo as OrderRepository
    Client->>Route: GET /v1/orders/unknown
    Route->>Q: get("unknown")
    Q->>Repo: get("unknown")
    Repo-->>Route: OrderNotFoundError
    Route-->>Client: 404 order-not-found problem+json
```

### Storage failure

```mermaid
sequenceDiagram
    actor Client
    participant UC as PlaceOrder
    participant Repo as JsonFileOrderRepository
    participant Errors as error handlers
    Client->>UC: POST /v1/orders
    UC->>Repo: add(order)
    Repo-->>UC: InfrastructureError (disk full, corrupt file)
    UC-->>Errors: InfrastructureError
    Errors->>Errors: log error with traceback and request_id
    Errors-->>Client: 500 internal problem+json, no internals leaked
    Note over UC: the event is not published because the write failed
```

### A subscriber fails after the order is stored

```mermaid
sequenceDiagram
    participant UC as PlaceOrder
    participant Bus as InMemoryEventBus
    participant Handler as failing subscriber
    UC->>Bus: publish(OrderPlaced)
    Bus->>Handler: handler(event)
    Handler-->>Bus: exception
    Bus->>Bus: log "event handler failed" with order_id
    Bus-->>UC: returns, the order stays placed
    Note over Bus: for guaranteed delivery use an outbox or queue adapter
```

### Command line

```mermaid
sequenceDiagram
    actor User
    participant CLI as interfaces.cli.main
    participant Boot as build_container
    participant UC as PlaceOrder
    User->>CLI: order-pricing --customer c-1 --line BOOK:12.50:2
    CLI->>Boot: build_container()
    Boot-->>CLI: Container
    CLI->>UC: execute(command)
    alt success
        UC-->>CLI: Order
        CLI-->>User: totals on stdout, exit 0
    else DomainError
        UC-->>CLI: error
        CLI-->>User: message on stderr, exit 2
    end
```

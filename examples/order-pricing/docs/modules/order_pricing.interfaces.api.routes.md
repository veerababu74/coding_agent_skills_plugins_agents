# `order_pricing.interfaces.api.routes`

<!-- Sections between pycraft:begin/end markers are generated from the code: refresh them with `module_docs.py outline`. Edit everything else by hand. -->

## Overview

One router module per resource. Handlers are thin: they receive validated
input and a use case through dependency injection, call it, and convert the
result to a response model. Status codes, `Location` headers and the
OpenAPI documentation (summaries, descriptions, documented error responses)
live here; error mapping lives in `interfaces.api.errors`.

| Method and path | Handler | Use case | Success |
|---|---|---|---|
| `POST /v1/orders` | `place_order` | `PlaceOrder.execute` | 201 + `Location` |
| `GET /v1/orders/{order_id}` | `get_order` | `OrderQueries.get` | 200 |
| `GET /v1/orders?limit=&offset=` | `list_orders` | `OrderQueries.page` | 200 page with `next_offset` |
| `GET /health/live` | `live` | none | 200 while the process runs |
| `GET /health/ready` | `ready` | none | 200 when it can serve traffic |

<!-- pycraft:begin modules -->
| Module | Purpose |
|---|---|
| `__init__.py` | One router module per resource. |
| `health.py` | Health probes for load balancers and orchestrators. No auth, no heavy work. |
| `orders.py` | ``/v1/orders`` resource. Handlers only translate HTTP <-> use cases. |
<!-- pycraft:end modules -->

## Public API

<!-- pycraft:begin class-diagram -->
This package has no classes; see the functions below.
<!-- pycraft:end class-diagram -->

<!-- pycraft:begin api -->
### Functions

| Function | Module | Signature | What it does |
|---|---|---|---|
| `live` | `health.py` | `live() -> dict[str, str]` | Report that the process is up. |
| `ready` | `health.py` | `ready() -> dict[str, str]` | Report that the service can take traffic (extend with dependency checks). |
| `place_order` | `orders.py` | `place_order(payload: OrderCreate, request: Request, response: Response, use_case: PlaceOrderDep) -> OrderOut` | Create an order from the request body. |
| `get_order` | `orders.py` | `get_order(order_id: str, queries: OrderQueriesDep) -> OrderOut` | Return one order by id. |
| `list_orders` | `orders.py` | `list_orders(queries: OrderQueriesDep, limit: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = DEFAULT_PAGE_SIZE, offset: Annotated[int, Query(ge=0)] = 0) -> OrderPage` | Return a page of orders. |
<!-- pycraft:end api -->

## How it works

```mermaid
flowchart LR
    post(["POST /v1/orders"]) --> place_order["place_order"] --> uc1["PlaceOrder.execute"]
    get(["GET /v1/orders/id"]) --> get_order["get_order"] --> uc2["OrderQueries.get"]
    list(["GET /v1/orders"]) --> list_orders["list_orders"] --> uc3["OrderQueries.page"]
    live(["GET /health/live"]) --> liveh["live"]
    ready(["GET /health/ready"]) --> readyh["ready"]
```

### Scenarios

**Paginate through orders.**

```mermaid
sequenceDiagram
    actor Client
    participant Route as list_orders
    participant Q as OrderQueries
    Client->>Route: GET /v1/orders?limit=2&offset=0
    Route->>Q: page(limit=2, offset=0)
    Q-->>Route: Page(has_more=true)
    Route-->>Client: items + next_offset=2
    Client->>Route: GET /v1/orders?limit=2&offset=2
    Route->>Q: page(limit=2, offset=2)
    Q-->>Route: Page(has_more=false)
    Route-->>Client: items + next_offset=null
```

**Out-of-range query parameters.** `limit=500` fails the `Query(le=100)`
check before the handler runs, and the client gets a 422 validation error
naming `query.limit`.

## Connections


<!-- pycraft:begin connections -->
**Depends on:** `order_pricing.application`, `order_pricing.domain`, `order_pricing.interfaces.api`

**Used by:** `order_pricing.interfaces.api`

**Third-party libraries:** `fastapi`

```mermaid
flowchart LR
    order_pricing_interfaces_api_routes["order_pricing.interfaces.api.routes"]:::current
    order_pricing_interfaces_api_routes --> order_pricing_application["order_pricing.application"]
    order_pricing_interfaces_api_routes --> order_pricing_domain["order_pricing.domain"]
    order_pricing_interfaces_api_routes --> order_pricing_interfaces_api["order_pricing.interfaces.api"]
    order_pricing_interfaces_api["order_pricing.interfaces.api"] --> order_pricing_interfaces_api_routes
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
print(client.get("/health/live").json())  # {'status': 'ok'}
print(client.get("/v1/orders", params={"limit": 500}).status_code)  # 422
```

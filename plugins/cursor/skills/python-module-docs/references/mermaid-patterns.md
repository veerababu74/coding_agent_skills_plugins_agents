# Mermaid Patterns per Scenario

Copy a pattern, then rename the participants after your real classes and
methods. Every block here renders with mermaid-cli 11+.

## Main flow (flowchart)

```mermaid
flowchart TD
    request(["POST /v1/orders"]) --> validate{"command valid?"}
    validate -- no --> reject["422 with field errors"]
    validate -- yes --> price["PricingService.price(cart)"]
    price --> save["OrderRepository.add(order)"]
    save --> publish["EventBus.publish(OrderPlaced)"]
    publish --> respond(["201 Created"])
```

## Happy path (sequence)

```mermaid
sequenceDiagram
    actor Client
    participant API as orders router
    participant UC as PlaceOrder
    participant Repo as OrderRepository
    Client->>API: POST /v1/orders
    API->>UC: execute(PlaceOrderCommand)
    UC->>Repo: add(order)
    Repo-->>UC: saved
    UC-->>API: OrderView
    API-->>Client: 201 Created
```

## Validation error and not found (alt)

```mermaid
sequenceDiagram
    participant API as orders router
    participant UC as PlaceOrder
    participant Catalog as ProductCatalog
    API->>UC: execute(command)
    UC->>Catalog: get(sku)
    alt product exists
        Catalog-->>UC: Product
        UC-->>API: OrderView
    else unknown sku
        Catalog-->>UC: None
        UC-->>API: raise ProductNotFoundError
        Note over API: mapped to 404 problem+json
    end
```

## Dependency failure, retry and fallback

```mermaid
sequenceDiagram
    participant UC as AnswerQuestion
    participant CB as CircuitBreakerChatModel
    participant Main as primary model
    participant Backup as fallback model
    UC->>CB: complete(request)
    CB->>Main: complete(request)
    alt primary answers
        Main-->>CB: ChatResponse
    else timeout or 5xx after SDK retries
        Main-->>CB: LLMUnavailableError
        CB->>Backup: complete(request)
        Backup-->>CB: ChatResponse (fallback_used)
    end
    CB-->>UC: ChatResponse
    opt everything failed
        UC-->>UC: degraded answer, no exception to the user
    end
```

## Limits (loop with break)

```mermaid
sequenceDiagram
    participant Agent as SupportAgent
    participant Model as ChatModel
    participant Tool as Tool
    loop at most max_steps
        Agent->>Model: complete(messages)
        Model-->>Agent: tool_use
        Agent->>Tool: run(arguments)
        Tool-->>Agent: result (errors become is_error results)
        break token budget or time limit reached
            Agent-->>Agent: stop with status budget_limit or time_limit
        end
    end
```

## Lifecycle (state)

```mermaid
stateDiagram-v2
    [*] --> Closed
    Closed --> Open: failures reach threshold
    Open --> HalfOpen: cool-down elapsed
    HalfOpen --> Closed: trial call succeeds
    HalfOpen --> Open: trial call fails
```

## Async work and events (par)

```mermaid
sequenceDiagram
    participant UC as PlaceOrder
    participant Bus as EventBus
    participant Mail as EmailNotifier
    participant Stats as SalesProjection
    UC-)Bus: publish(OrderPlaced)
    par notify customer
        Bus-)Mail: handle(OrderPlaced)
    and update read model
        Bus-)Stats: handle(OrderPlaced)
    end
```

## Data model (entity relationship)

```mermaid
erDiagram
    CUSTOMER ||--o{ ORDER : places
    ORDER ||--|{ ORDER_LINE : contains
    PRODUCT ||--o{ ORDER_LINE : "appears in"
```

## Layers (architecture flowchart)

```mermaid
flowchart TD
    subgraph interfaces
        api["HTTP API"]
        cli["CLI"]
    end
    bootstrap["bootstrap (composition root)"]
    application["application (use cases)"]
    domain["domain (models, rules, ports)"]
    infrastructure["infrastructure (adapters)"]
    api --> bootstrap
    cli --> bootstrap
    bootstrap --> application
    bootstrap --> infrastructure
    application --> domain
    infrastructure --> domain
```

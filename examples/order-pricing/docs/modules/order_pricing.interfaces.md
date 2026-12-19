# `order_pricing.interfaces`

<!-- Sections between pycraft:begin/end markers are generated from the code: refresh them with `module_docs.py outline`. Edit everything else by hand. -->

## Overview

Entry points. Each one translates its own input format into a use-case
call and the result back into its own output format; none holds business
rules. This package holds the command-line interface (`cli.py`); the HTTP
API is the `interfaces.api` subpackage.

The CLI parses `--line SKU:PRICE:QTY` and `--param key=value` arguments,
builds a `PlaceOrderCommand`, and calls `PlaceOrder` from the container. It
maps outcomes to exit codes: `0` success, `2` invalid input (a
`DomainError`), `1` unexpected failure.

<!-- pycraft:begin modules -->
| Module | Purpose |
|---|---|
| `__init__.py` | Entry points (CLI and HTTP API) that translate input into use-case calls. |
| `cli.py` | Command-line entry point: parse input, call the application, format output. |
<!-- pycraft:end modules -->

## Public API

<!-- pycraft:begin class-diagram -->
This package has no classes; see the functions below.
<!-- pycraft:end class-diagram -->

<!-- pycraft:begin api -->
### Functions

| Function | Module | Signature | What it does |
|---|---|---|---|
| `parse_line` | `cli.py` | `parse_line(raw: str) -> OrderLineInput` | Parse ``SKU:PRICE:QTY``. |
| `parse_param` | `cli.py` | `parse_param(raw: str) -> tuple[str, str]` | Parse ``key=value``. |
| `build_parser` | `cli.py` | `build_parser() -> argparse.ArgumentParser` | Define the CLI arguments. |
| `main` | `cli.py` | `main(argv: Sequence[str] \| None = None) -> int` | Run the CLI and return a process exit code. |
<!-- pycraft:end api -->

## How it works

```mermaid
flowchart TD
    argv(["order-pricing --customer c-1 --line BOOK:12.50:2"]) --> parse["build_parser().parse_args()"]
    parse -- malformed line or param --> usage["argparse error, exit 2"]
    parse --> container["build_container() + configure_logging()"]
    container --> command["PlaceOrderCommand"]
    command --> execute["container.place_order.execute(command)"]
    execute -- DomainError --> invalid["message on stderr, exit 2"]
    execute -- other AppError --> failure["logged with traceback, exit 1"]
    execute --> printed(["order id and totals on stdout, exit 0"])
```

### Scenarios

**Order placed.**

```mermaid
sequenceDiagram
    actor User
    participant CLI as cli.main
    participant UC as PlaceOrder
    User->>CLI: --customer c-1 --line BOOK:12.50:2 --discount percentage --param percent=10
    CLI->>UC: execute(PlaceOrderCommand)
    UC-->>CLI: Order
    CLI-->>User: order 3f2a...: subtotal 25.00 - discount 2.50 = total 22.50
```

**Rejected input.**

```mermaid
sequenceDiagram
    actor User
    participant CLI as cli.main
    participant UC as PlaceOrder
    User->>CLI: --line BOOK:12.50:0
    CLI->>UC: execute(command)
    UC-->>CLI: InvalidOrderLineError
    CLI-->>User: "error: Quantity must be > 0, got 0" and exit code 2
```

## Connections


<!-- pycraft:begin connections -->
**Depends on:** `order_pricing`, `order_pricing.application`, `order_pricing.domain`

**Used by:** no other package (entry point)

**Third-party libraries:** none

```mermaid
flowchart LR
    order_pricing_interfaces["order_pricing.interfaces"]:::current
    order_pricing_interfaces --> order_pricing["order_pricing"]
    order_pricing_interfaces --> order_pricing_application["order_pricing.application"]
    order_pricing_interfaces --> order_pricing_domain["order_pricing.domain"]
    classDef current stroke-width:3px
```
<!-- pycraft:end connections -->

## Examples

```python
from order_pricing.interfaces.cli import main, parse_line

print(parse_line("BOOK:12.50:2"))  # OrderLineInput(sku='BOOK', unit_price=Decimal('12.50'), ...)
exit_code = main(["--customer", "c-1", "--line", "BOOK:12.50:2"])
print(exit_code)  # 0
```

From a shell: `uv run order-pricing --customer c-1 --line BOOK:12.50:2 --discount bulk --param min_quantity=2 --param percent=5`.

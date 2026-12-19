---
name: python-module-docs
description: Document Python modules, packages and applications so any developer can see what is inside (classes, methods, functions, signatures), how it works, how the pieces connect, with runnable examples and Mermaid diagrams - class diagrams, flowcharts, a sequence diagram per scenario (happy path, errors, retries, fallbacks), state diagrams - plus an architecture page. Use whenever you create or change a module, package or application, when asked to document, explain or diagram code, or when the stop hook reports PDC codes.
---

# Module Documentation With Diagrams

Every package gets a page, `docs/modules/<package>.md`, and the application
gets `docs/architecture.md`. A developer new to the code should be able to
read the page and know **what is inside, how it works, how it connects, and
how to use it** without opening the source.

Docstrings explain one function (python-docs-comments skill). These pages
explain how the functions and classes work **together**.

## Workflow

1. **Generate the reference.** Run the outline tool from the project root:

   ```bash
   python3 <kit>/hooks/scripts/module_docs.py outline   # or: make docs-outline
   ```

   It creates a page for each package with public code and the architecture
   page, and fills the parts derivable from code between
   `<!-- pycraft:begin NAME -->` / `<!-- pycraft:end NAME -->` markers:
   - `modules`: each file and its purpose (module docstring),
   - `class-diagram`: Mermaid class diagram with inheritance, Protocol
     implementations (`Port <|.. Adapter`) and constructor dependencies,
   - `api`: each class (kind, how to create it, every public method and
     property with signature and summary) and each function,
   - `connections`: packages it depends on and that use it, third-party
     libraries, and a dependency flowchart,
   - `components` (architecture page): package table and dependency graph.

   Re-run it after every code change: it refreshes only the generated
   blocks and never touches what you wrote. Better docstrings make a better
   reference, so fix weak summaries in the code, not in the page.

2. **Write what code can't tell** (replace every `TODO(docs)`):
   - **Overview**: what the package is for, who calls it, the design idea
     (which pattern, which port it implements, why it's split this way).
   - **How it works**: the main flow in a few sentences and a flowchart.
     Then `### Scenarios`: one `sequenceDiagram` per scenario that behaves
     differently: happy path, invalid input, each dependency failing, retry
     or fallback, empty result, limits hit. Add a `stateDiagram-v2` for
     anything with states (circuit breaker, order lifecycle, job status).
   - **Examples**: a short runnable example of the main use and one of an
     error case, using the real public API.

3. **Write the architecture page**: Overview (what the app does, entry
   points), Components (layers and the import rule, plus the generated
   graph), Scenarios (end-to-end sequence diagrams across packages for each
   user-visible flow and each failure mode).

4. **Check** (the stop hook runs this on the packages you changed):

   ```bash
   python3 <kit>/hooks/scripts/module_docs.py check     # or: make docs
   make docs-render   # optional: renders every diagram with mermaid-cli (needs Node)
   ```

## What "all scenarios" means

For each public entry point, list the paths through it and draw each one
that a reader would otherwise have to discover by reading code:

| Scenario | Draw it when | Diagram |
|---|---|---|
| Happy path | always | `sequenceDiagram` |
| Invalid input / validation error | input is checked | `sequenceDiagram` with `alt` |
| Dependency fails (DB, HTTP, LLM) | there's an external call | `sequenceDiagram` with `alt` / `break` |
| Retry, fallback, circuit breaker | resilience logic exists | `sequenceDiagram` + `stateDiagram-v2` |
| Empty / not found | lookups can miss | `alt` branch |
| Limits (timeouts, budgets, max steps) | loops or long work | `loop` + `break` |
| Lifecycle | objects change state | `stateDiagram-v2` |
| Data model | persistent entities | `erDiagram` |
| Async / events | queues, background jobs, events | `sequenceDiagram` with `par` or async arrows |

Several small diagrams beat one huge one. Name participants after the real
classes so the reader can find them in the API section.

## Page shape

```markdown
# `shop.application`

## Overview
Use cases for placing and pricing orders. The API and CLI call these; they
depend only on domain ports, so storage and payment providers are swappable.

<!-- pycraft:begin modules --> ... <!-- pycraft:end modules -->

## Public API
<!-- pycraft:begin class-diagram --> ... <!-- pycraft:end class-diagram -->
<!-- pycraft:begin api --> ... <!-- pycraft:end api -->

## How it works
`PlaceOrder.execute` validates the command, prices the cart with the
discount strategies, saves the order and publishes `OrderPlaced`.
(flowchart)

### Scenarios
#### Happy path (sequenceDiagram)
#### Unknown product (sequenceDiagram with alt)
#### Payment provider down (sequenceDiagram with alt + retry)

## Connections
<!-- pycraft:begin connections --> ... <!-- pycraft:end connections -->

## Examples
(python block: build the use case with in-memory adapters and call it)
```

## Checks (PDC codes)

| Code | Problem | Fix |
|---|---|---|
| PDC101 | Package has no page | `module_docs.py outline`, then write it |
| PDC102 | Public class/function/method not mentioned | keep the generated `api` block, or describe it |
| PDC103 | No hand-written flow diagram | add a flowchart / sequence diagram outside generated blocks |
| PDC104 | Mermaid block malformed | known diagram type, `end` for every `alt`/`loop`/`subgraph`, quote labels with `()` |
| PDC105 | Python example doesn't parse | fix the example |
| PDC106 | Page documents a removed symbol | delete or rename the section |
| PDC107 | Required section missing | add `## Overview`, `## Public API`, `## How it works`, `## Connections`, `## Examples` |
| PDC108 | Several packages, no architecture page | `module_docs.py outline`, then write it |
| PDC109 | `TODO(docs)` left | write the real content |
| PDC110 | Generated block out of date | `module_docs.py outline` |

Configure in `pyproject.toml`:

```toml
[tool.pycraft.docs]
docs-dir = "docs/modules"              # where package pages live
architecture-page = "docs/architecture.md"
required-sections = ["Overview", "Public API", "How it works", "Connections", "Examples"]
disable = []                           # e.g. ["PDC108"] for a single-package library
enabled = true                         # false turns the check off for this project
```

One page can opt out of a code with `<!-- docs: ignore[PDC107] reason -->`.

## Mermaid rules that avoid broken diagrams

- Start with the diagram type: `flowchart TD`, `sequenceDiagram`,
  `classDiagram`, `stateDiagram-v2`, `erDiagram`.
- Quote labels with punctuation: `A["execute(command)"]`, not `A[execute(command)]`.
- Close every `alt` / `opt` / `loop` / `par` / `critical` / `break` /
  `rect` / `subgraph` with `end`.
- Use real names (classes, methods, packages); keep each diagram under ~15
  nodes and split by scenario when it grows.
- Solid arrows for calls, dashed (`-->>`) for returns; `-)` for async
  messages; `Note over A,B:` for invariants.

See `references/mermaid-patterns.md` for a ready pattern for each scenario.

## Reference implementations

`examples/order-pricing/docs/` and `examples/support-assistant/docs/` have a
complete page for every package and an architecture page with scenarios.
Agent: docs-writer.

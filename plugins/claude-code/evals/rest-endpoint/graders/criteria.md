---
type: llm
weight: 3
---

The endpoint is thin: it validates input with a schema, calls a service or use case, and maps the result; no database or business rules in the route function. Creating returns 201 with the created resource (or a Location header). A duplicate name maps to 409 Conflict with a structured error body (RFC 9457 problem details or a consistent error schema). Price uses Decimal, not float. Types and docstrings are present.

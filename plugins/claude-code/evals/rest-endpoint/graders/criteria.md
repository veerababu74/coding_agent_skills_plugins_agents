---
type: llm
weight: 3
---

Judge the endpoint code shown in the reply. Pass when most of these hold: the route is thin (validates with a schema, calls ProductService.create, maps the result; no storage or business rules in the route); success returns 201 with the created product; DuplicateProductError maps to 409 with a structured error body; price is Decimal, not float; the service is injected (Depends or app state), not created inside the route. Minor omissions such as missing docstrings do not fail the case.

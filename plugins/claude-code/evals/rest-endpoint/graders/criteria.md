---
type: llm
weight: 2
---

Judge the code shown in the reply. Pass if all, or all but one, of these hold: the route is thin and calls ProductService.create, which is injected with Annotated[..., Depends(...)] rather than created in the route; success returns 201 with the created product and a Location header; a duplicate name returns 409 as an RFC 9457 problem details body (application/problem+json with type, title, status, detail), mapped in one place; price is Decimal with validation (positive, bounded decimal places) and stock cannot be negative; and tests cover both the 201 and the 409 responses.

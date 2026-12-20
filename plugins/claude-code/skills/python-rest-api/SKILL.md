---
name: python-rest-api
description: Add, change or review REST endpoints in FastAPI, Flask or Django/DRF - routes, status codes, Location, problem details, schemas, auth, tests. Use whenever adding or changing an HTTP endpoint, route, router, view or serializer.
---

# Production REST APIs in Python

An endpoint is an **adapter**: it translates HTTP into a use-case call and
the result back into HTTP. Business rules never live in routes, views,
serializers or ORM models. That one rule is what lets an API grow from 5 to
500 endpoints and survive a framework change.

## Workflow

1. **Detect the framework** from `pyproject.toml` / imports and open its
   reference: `references/fastapi.md`, `references/flask.md` or
   `references/django.md`. Follow the project's existing conventions.
2. **Design the contract first** (`references/rest-design.md`): resources,
   URLs, methods, request/response schemas, status codes, errors,
   pagination, auth. For a new API surface, write it as a short table before
   coding.
3. **Implement in layers**:
   `router/view (HTTP only)` -> `application service (use case)` ->
   `domain` <- `repository adapter`. Wire dependencies in the composition
   root / app factory.
4. **Errors**: raise domain errors in the core; map them to HTTP **in one
   place** (exception handlers) as `application/problem+json`.
5. **Logging**: request-id middleware + one access log line per request
   (see the `python-logging` skill).
6. **Document**: summary, description, response models, error responses and
   examples on every endpoint (see the `python-docs-comments` skill).
7. **Write the tests in the same change, even when not asked**:
   `tests/test_<resource>_api.py` drives the endpoint through the framework's
   test client with fake dependencies and covers the success response
   (status, body, `Location` on create) and every mapped error (404, 409,
   422 as problem+json). Add unit tests for any new service logic.
8. Run the project gates (ruff, mypy, pytest).

## Create endpoints (POST) at a glance

```python
@router.post("", status_code=status.HTTP_201_CREATED, response_model=ProductOut)
def create_product(
    body: ProductIn, service: ProductServiceDep, request: Request, response: Response
) -> ProductOut:
    product = service.create(body.name, body.price, body.stock)
    response.headers["Location"] = str(request.url_for("get_product", product_id=product.id))
    return ProductOut.from_domain(product)
```

`ProductServiceDep = Annotated[ProductService, Depends(get_product_service)]`;
`DuplicateProductError` becomes `409 application/problem+json` in the app's
exception handlers, not in the route.

## Non-negotiables

**Contract**
- Plural nouns for collections, ids for items: `GET /v1/orders`,
  `GET /v1/orders/{order_id}`. No verbs in paths (`/createOrder`);
  for real actions, use a sub-resource: `POST /v1/orders/{id}/cancellation`.
- Methods with correct semantics: GET is safe; PUT and DELETE are idempotent;
  PATCH is a partial update; POST creates or triggers.
- Status codes: `201` + `Location` on create, `204` on empty success, `400`
  malformed, `401` unauthenticated, `403` forbidden, `404` missing, `409`
  conflict, `422` validation, `429` rate-limited, `500` never on purpose.
- Explicit request and response schemas (Pydantic / marshmallow / DRF
  serializers). **Never return ORM objects or raw dicts from the DB**, and
  never accept unknown fields silently on writes.
- Consistent JSON style (`snake_case`), ISO-8601 UTC timestamps, money as a
  decimal **string** plus currency, ids as strings.
- Collections are always paginated with a bounded `limit`.
- Version in the path (`/v1`). Additive changes only within a version.

**Robustness and security**
- Validate at the edge (types, ranges, lengths, enums); the domain also
  guards its own invariants.
- Authentication on every non-public endpoint; authorisation checked per
  resource (object-level). Never trust ids from the client to imply
  ownership.
- `POST` endpoints that create money or messages accept an
  `Idempotency-Key` header.
- Timeouts on every outbound call; no blocking I/O in `async def` handlers.
- Errors never leak stack traces, SQL or internal hostnames. Log details
  server-side with the request id; return a generic 500 problem.
- Rate limiting, CORS allow-list, request size limits and security headers
  are set up at the app or gateway level.

**Maintainability**
- One router/blueprint/viewset module per resource, kept thin (< ~15 lines
  per handler).
- Dependencies injected (FastAPI `Depends`, Flask app extensions/factory,
  Django service functions), so tests can swap them without patching.
- Configuration via settings objects; no `os.environ` in handlers.
- App factory (`create_app(settings)`) for every framework, so tests build
  isolated apps.

## References
- `references/rest-design.md`: URL design, methods, status codes, problem
  details, pagination, filtering, versioning, idempotency, caching,
  checklist
- `references/fastapi.md`: layout, app factory, routers, schemas, DI,
  errors, middleware, async, testing
- `references/flask.md`: app factory, blueprints, validation, error
  handlers, logging, testing
- `references/django.md`: Django REST Framework layout, service layer,
  serializers, viewsets, exceptions, settings, testing

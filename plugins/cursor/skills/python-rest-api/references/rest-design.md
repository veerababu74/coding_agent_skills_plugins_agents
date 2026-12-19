# REST Design Guide (framework-independent)

## 1. Resources and URLs

| Action | Method & path | Success |
|---|---|---|
| List | `GET /v1/orders?status=open&limit=20&cursor=...` | 200 |
| Read | `GET /v1/orders/{order_id}` | 200 |
| Create | `POST /v1/orders` | 201 + `Location: /v1/orders/{id}` |
| Replace | `PUT /v1/orders/{order_id}` | 200 (or 204) |
| Partial update | `PATCH /v1/orders/{order_id}` | 200 |
| Delete | `DELETE /v1/orders/{order_id}` | 204 |
| Sub-collection | `GET /v1/customers/{customer_id}/orders` | 200 |
| Action (non-CRUD) | `POST /v1/orders/{order_id}/cancellation` | 202 or 200 |

- Lowercase, hyphenated path segments (`/payment-methods`); plural nouns.
- Max nesting of one parent (`/customers/{id}/orders`); beyond that, filter
  instead (`/orders?customer_id=`).
- Opaque string ids (UUID/ULID), never auto-increment ints, which leak
  volume and invite enumeration.

## 2. Status codes

| Code | When |
|---|---|
| 200 OK | Successful read/update with a body |
| 201 Created | Resource created; include `Location` and the representation |
| 202 Accepted | Work queued; return a status resource URL |
| 204 No Content | Success, no body (DELETE, some PUTs) |
| 400 Bad Request | Malformed syntax (bad JSON, wrong content type) |
| 401 Unauthorized | Missing/invalid credentials (send `WWW-Authenticate`) |
| 403 Forbidden | Authenticated but not allowed |
| 404 Not Found | Resource absent **or** not visible to this caller |
| 405 Method Not Allowed | Wrong method on an existing path |
| 409 Conflict | State conflict: duplicate, version mismatch, invalid transition |
| 412 Precondition Failed | `If-Match` ETag mismatch |
| 415 Unsupported Media Type | Wrong `Content-Type` |
| 422 Unprocessable Content | Well-formed but fails validation/business rules |
| 429 Too Many Requests | Rate limit; send `Retry-After` |
| 500 Internal Server Error | Unexpected failure: generic body, details only in logs |
| 503 Service Unavailable | Dependency down / maintenance; send `Retry-After` |

Map domain errors to codes in **one** table (exception handlers), e.g.
`NotFoundError -> 404`, `ConflictError -> 409`, `DomainValidationError -> 422`,
`PermissionDeniedError -> 403`.

## 3. Errors: RFC 9457 Problem Details

`Content-Type: application/problem+json`
```json
{
  "type": "https://api.example.com/problems/insufficient-stock",
  "title": "Insufficient stock",
  "status": 409,
  "detail": "Only 2 units of SKU-123 are available.",
  "instance": "/v1/orders",
  "request_id": "7f3c9a...",
  "errors": [
    {"field": "lines[0].quantity", "message": "must be <= 2"}
  ]
}
```
- `type` is a stable identifier clients can switch on; `title` is constant
  per type; `detail` is human-readable for this occurrence.
- Always include `request_id` (also in the `X-Request-ID` header) so support
  can find the log line.
- Validation errors list every failing field, not just the first.
- 500s: `title: "Internal Server Error"`, no detail from the exception.

## 4. Request and response schemas

- Separate schemas per direction: `OrderCreate` (input), `OrderUpdate`
  (PATCH, all optional), `OrderOut` (output). Never reuse the ORM model.
- Reject unknown fields on input (`extra="forbid"` / `unknown = RAISE`).
- Constraints in the schema: lengths, ranges, regex, enums, list sizes.
- Output: only fields the client needs; never internal flags, hashes or
  foreign secrets.
- Timestamps: ISO 8601 with timezone, UTC (`2025-01-31T12:00:00Z`).
- Money: `{"amount": "19.99", "currency": "EUR"}` as decimal strings, never
  floats.
- Envelope for lists only: `{"items": [...], "next_cursor": "..."}`. Single
  resources are returned bare.

## 5. Pagination, filtering, sorting

- **Cursor pagination** (`?limit=20&cursor=opaque`) for large or changing
  data; **offset** (`?limit=20&offset=40`) is fine for small admin lists.
- Enforce `1 <= limit <= 100` with a default (e.g. 20).
- Response: `{"items": [...], "next_cursor": "..." | null}` (plus
  `"total"` only if it's cheap).
- Filters as query params named like fields: `?status=open&created_after=...`.
- Sorting: `?sort=-created_at,id` with an allow-list of sortable fields.

## 6. Versioning and evolution

- URL major version `/v1`. Within a version, only **additive** changes:
  new optional fields, new endpoints, new enum values (documented as
  extensible).
- Breaking change -> `/v2`, run both, announce deprecation with
  `Deprecation`/`Sunset` headers and a log line when the old version is
  called.

## 7. Idempotency and concurrency

- Clients send `Idempotency-Key: <uuid>` on POST that creates
  payments/orders/messages. Store key + request hash + response for
  24h or more; replay returns the stored response; same key with a different
  body returns 422.
- Optimistic locking: return `ETag` (version) on GET; require
  `If-Match` on PUT/PATCH; mismatch returns 412.

## 8. Security checklist (OWASP API Top 10)

- Object-level authorisation on every id lookup (BOLA is the #1 API bug).
- Function-level authorisation: admin routes need admin scopes.
- Property-level: clients can't set `is_admin`, `owner_id`, `price` unless
  allowed (explicit input schemas prevent mass assignment).
- Rate limiting and request size limits; pagination caps.
- Auth: OAuth2/OIDC bearer tokens or signed sessions; never secrets in query
  strings; HTTPS only; short-lived tokens.
- CORS: explicit origin allow-list; no `*` with credentials.
- Security headers at the edge: HSTS, `X-Content-Type-Options: nosniff`.
- SSRF: validate and allow-list any URL the server fetches on a client's
  behalf.
- Inventory: every endpoint documented in OpenAPI; remove unused ones.

## 9. Performance and caching

- Avoid N+1 queries: eager-load (`selectinload`, `select_related` /
  `prefetch_related`).
- `Cache-Control` and `ETag` on cacheable GETs; `304 Not Modified` support.
- Long work goes to a job queue and returns `202` with a status URL.
- Compression (gzip/br) at the server or gateway.

## 10. Observability

- `X-Request-ID`: accept from the caller or generate; echo it in the
  response; bind it to every log line; forward it to downstream calls.
- One access log per request: method, route template, status, duration_ms,
  user/tenant id.
- Health endpoints: `GET /health/live` (process up) and `GET /health/ready`
  (dependencies reachable), with no auth and no heavy work.
- Metrics: request count, latency histogram, error rate per route.

## Contract review checklist
- [ ] Nouns, plural, versioned, max one nesting level
- [ ] Correct method semantics and status codes (201 + Location, 204, 404 vs 403)
- [ ] Separate input/output schemas, unknown fields rejected
- [ ] Problem-details errors with request_id; no internals leaked
- [ ] Every collection paginated with a capped limit
- [ ] AuthN on all non-public routes, object-level AuthZ on every id
- [ ] Idempotency for create-money/message POSTs; ETags for concurrent edits
- [ ] OpenAPI: summary, description, examples, error responses
- [ ] Tests through HTTP for success, validation, 404, auth and conflict paths

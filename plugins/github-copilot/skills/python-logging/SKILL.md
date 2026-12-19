---
name: python-logging
description: Add or fix production logging and observability in Python - structured JSON logs, request/correlation IDs, log levels, secret redaction, exception logging, and integration with FastAPI, Flask, Django, Celery and CLIs. Use when adding logging, replacing print statements, debugging "we can't see what happened in prod", setting up a new service, or reviewing log quality.
---

# Production Logging

Logs are an interface for the on-call engineer at 3 a.m. Each line should
answer **what happened, to which entity, for which request, and how badly**,
and must never leak secrets.

## Setup (once per process)

1. Copy `assets/logging_config.py` into the project (e.g.
   `src/<pkg>/logging_config.py`). It's stdlib-only and tested, and gives you
   JSON/console formatters, `log_context` and secret redaction.
2. Call `configure_logging(...)` **only in the entry point** (composition
   root, `main()`, ASGI/WSGI app factory, Django settings `LOGGING`). Library
   code never configures logging.
3. Settings drive it: `LOG_LEVEL`, `LOG_JSON` (true in production, false
   locally), `SERVICE_NAME`.

## Rules for every log call

```python
logger = logging.getLogger(__name__)  # module-level, one per module

logger.info("order placed", extra={"order_id": order.id, "total": str(total)})
```

- **Message = constant event name** (`"order placed"`, `"payment declined"`);
  variable data goes in `extra=`. That keeps logs searchable and groupable.
  Never use f-strings in log calls (ruff `G004` enforces this).
- **Levels**:
  | Level | Use for | Example |
  |---|---|---|
  | DEBUG | Developer diagnostics, off in prod | `"cache miss"` |
  | INFO | Business events and lifecycle | `"order placed"`, `"server started"` |
  | WARNING | Unexpected but handled; may need attention | `"retrying payment"`, `"deprecated endpoint used"` |
  | ERROR | Operation failed; someone should look | `"order sync failed"` |
  | CRITICAL | Service can't function | `"database unreachable at startup"` |
- **Exceptions**: inside `except`, use `logger.exception("...")` (includes the
  traceback). Log an exception **once**, where it's handled, not at every
  layer it passes through. Re-raise with `raise ... from exc` without logging.
- **Context, not repetition**: bind `request_id`, `user_id`, `tenant_id` and
  `job_id` once with `log_context(...)` in middleware or job wrappers; every
  log line inside picks them up.
- **Never log** passwords, tokens, API keys, full card numbers, session
  cookies, or personal data beyond IDs. The redaction filter is a safety net,
  not a licence.
- **No `print`** in application code (ruff `T20`). CLIs write *output* to
  `sys.stdout` explicitly and *diagnostics* to the logger.
- Log at **boundaries**: incoming request (method, path, status, duration),
  outgoing calls (target, duration, outcome), state changes, and
  background-job start/finish. Don't log inside tight loops.
- Expensive values: guard with `if logger.isEnabledFor(logging.DEBUG):`.

## Framework integration

**FastAPI / Starlette**: middleware that sets the request id and access-logs:
```python
@app.middleware("http")
async def request_context(request: Request, call_next: RequestResponseEndpoint) -> Response:
    request_id = request.headers.get("X-Request-ID") or uuid4().hex
    started = time.perf_counter()
    with log_context(request_id=request_id):
        response = await call_next(request)
        logger.info(
            "request completed",
            extra={
                "method": request.method,
                "path": request.url.path,
                "status": response.status_code,
                "duration_ms": round((time.perf_counter() - started) * 1000, 1),
            },
        )
    response.headers["X-Request-ID"] = request_id
    return response
```
Run uvicorn with `log_config=None` (or `--log-config` pointing to yours) and
quiet `uvicorn.access` since the middleware replaces it.

**Flask**: `before_request` stores `g.request_id` and enters `log_context`;
`after_request` logs the access line and sets the header; `teardown_request`
exits the context. Call `configure_logging` in `create_app()` *before*
creating the app so Flask's logger propagates to root.

**Django**: put the dictConfig in `settings.LOGGING` (reference the
`JsonFormatter`/filters by dotted path with `"()"`), add a small middleware
that wraps `get_response` in `log_context(request_id=...)`, and set
`"django.server"`/`"django.db.backends"` levels explicitly.

**Celery / workers**: wrap each task in `log_context(task_id=..., task_name=...)`
using `task_prerun`/`task_postrun` signals; pass `request_id` through task
headers to keep the trail across services.

**Outbound HTTP**: forward `X-Request-ID` on calls to other services.

## Review checklist
- [ ] Logging configured exactly once, at the entry point
- [ ] `getLogger(__name__)` everywhere; no root-logger calls (`logging.info`)
- [ ] Constant messages + `extra`; no f-strings or `%` formatting done eagerly
- [ ] Correct levels; no ERROR for expected client mistakes (4xx = INFO/WARNING)
- [ ] Each exception logged once with traceback; none swallowed silently
- [ ] Request/correlation ID on every request-scoped line
- [ ] No secrets or personal data; redaction filter installed
- [ ] JSON in production, readable console in development

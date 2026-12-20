---
name: python-async
description: Write correct asyncio code - TaskGroup, timeouts, cancellation, no blocking calls, bounded concurrency, async HTTP and SQLAlchemy. Use for async def, asyncio, concurrency, background tasks or PCF5xx findings.
---

# Async and concurrency

`async` code is fast only when nothing blocks the event loop and every task has
an owner, a deadline and a way to be cancelled. Most async bugs are one of
five mistakes: a blocking call in a coroutine, a task nobody keeps, a swallowed
cancellation, a missing timeout, or unbounded fan-out. This skill prevents all
five. More recipes: `references/async-patterns.md`.

## First decide: do you need async?

| Work | Use | Why |
|---|---|---|
| Many slow network calls at once (HTTP, DB, LLM APIs) | `asyncio` | Thousands of waits on one thread |
| A web app on FastAPI / Starlette / Django async views | `async def` endpoints with async clients | The framework already runs a loop |
| A few calls, a script, a Flask or plain Django app | Plain sync code | Simpler to read, test and debug |
| CPU-heavy work (parsing, images, ML inference) | `ProcessPoolExecutor` (or a job queue) | The event loop gives no CPU parallelism |
| A sync library you must call from async code | `await asyncio.to_thread(func, ...)` | Keeps the loop free |

Rule: **one style per call path**. Don't sprinkle `asyncio.run()` inside sync
code that is itself called from async code; it fails with "event loop is
already running".

## The rules

1. **Never block the loop.** No `time.sleep`, `requests`, sync `httpx`,
   `subprocess.run`, `open()` on big files or sync DB drivers inside `async def`
   (PCF501). Use `asyncio.sleep`, `httpx.AsyncClient`,
   `asyncio.create_subprocess_exec`, async drivers (`asyncpg`, `aiosqlite`), or
   `asyncio.to_thread` for the rest.
2. **Every task has an owner.** Start concurrent work in
   `async with asyncio.TaskGroup() as tg:`; the block waits for all tasks,
   cancels the rest when one fails and raises an `ExceptionGroup`. A bare
   `asyncio.create_task(...)` whose result is dropped can be garbage-collected
   mid-run (PCF502).
3. **Every await on the network has a deadline.** `async with asyncio.timeout(s):`
   around the operation (it raises the built-in `TimeoutError`); client-level
   timeouts on `httpx.AsyncClient(timeout=...)`; `timeout=` on every `requests`
   call (PCF505).
4. **Cancellation must propagate.** Catch `asyncio.CancelledError` only to clean
   up, then `raise` (PCF503). Prefer `try/finally`. Never use a bare `except:`
   or `except BaseException:` that drops it.
5. **Bound the fan-out.** `asyncio.Semaphore(n)` (or a worker pool reading an
   `asyncio.Queue(maxsize=...)`) so 10,000 inputs don't open 10,000 connections
   or blow a provider's rate limit.
6. **One entry point.** `asyncio.run(main())` in `__main__` or let the framework
   own the loop. Inside coroutines use `asyncio.get_running_loop()`; never
   `asyncio.get_event_loop()` (PCF504).
7. **Tests ship with the code, even when not asked.** Add
   `tests/test_<module>.py` in the same change covering the success path and
   the failure paths: a timeout fires, an HTTP error is reported, the
   concurrency cap holds (see Testing below).
8. **Share clients, not sessions.** One `httpx.AsyncClient` / engine per process,
   created at startup and closed at shutdown (FastAPI `lifespan`). One
   `AsyncSession` per request or task, never shared between concurrent tasks.

## Structured concurrency

```python
import asyncio
from collections.abc import Iterable

import httpx


async def fetch_all(client: httpx.AsyncClient, urls: Iterable[str], limit: int = 10) -> list[bytes]:
    """Fetch every URL with at most ``limit`` requests in flight; fail fast on the first error."""
    gate = asyncio.Semaphore(limit)

    async def fetch(url: str) -> bytes:
        async with gate:
            response = await client.get(url)
            response.raise_for_status()
            return response.content

    async with asyncio.timeout(30):  # deadline for the whole batch
        async with asyncio.TaskGroup() as tg:
            tasks = [tg.create_task(fetch(url)) for url in urls]
    return [task.result() for task in tasks]
```

- Handle group failures with `except* httpx.HTTPStatusError as group:`; each
  sub-exception is in `group.exceptions`.
- Need partial results instead of fail-fast? Catch errors **inside** `fetch`
  and return a result object (`Ok | Failed`), so one bad URL doesn't cancel the
  rest. Don't reach for `gather(..., return_exceptions=True)` by default: it
  hides failures in a list nobody checks.

## Background work

- Work that must finish with the request: `TaskGroup` in the handler.
- Fire-and-forget inside a long-lived service: keep a strong reference.

```python
import asyncio
import logging
from collections.abc import Coroutine
from typing import Any

logger = logging.getLogger(__name__)


class BackgroundTasks:
    """Owns tasks started outside a TaskGroup so they are not garbage-collected."""

    def __init__(self) -> None:
        self._tasks: set[asyncio.Task[None]] = set()

    def start(self, coro: Coroutine[Any, Any, None]) -> None:
        task = asyncio.create_task(coro)
        self._tasks.add(task)
        task.add_done_callback(self._finished)

    def _finished(self, task: asyncio.Task[None]) -> None:
        self._tasks.discard(task)
        if not task.cancelled() and task.exception() is not None:
            logger.error("background task failed", exc_info=task.exception())

    async def shutdown(self, grace: float = 10) -> None:
        for task in self._tasks:
            task.cancel()
        async with asyncio.timeout(grace):
            await asyncio.gather(*self._tasks, return_exceptions=True)
```

- Work that must survive a restart (emails, payments, reports): a real queue
  (Celery, RQ, Arq, a cloud queue), not an in-process task.

## Cancellation and cleanup

```python
async def consume(queue: asyncio.Queue[Job]) -> None:
    while True:
        job = await queue.get()
        try:
            await handle(job)
        except Exception:
            logger.exception("job failed", extra={"job_id": job.id})
        finally:
            queue.task_done()
```

- `except Exception` does **not** catch `CancelledError` (it is a
  `BaseException`), so the worker still stops on cancel.
- Wrap cleanup that must finish even during cancellation in
  `asyncio.shield(...)` only when you also bound it with a timeout.
- Don't `await` slow work inside `finally` without a timeout; shutdown hangs.

## Async in frameworks

- **FastAPI**: `async def` endpoints must only await async I/O. A sync
  library? Write a plain `def` endpoint (FastAPI runs it in a thread pool) or
  wrap the call in `asyncio.to_thread`. Create clients and engines in
  `lifespan`, inject with `Depends`.
- **SQLAlchemy 2.x async**: `create_async_engine("postgresql+asyncpg://...")`,
  `async_sessionmaker(engine, expire_on_commit=False)`, one `AsyncSession` per
  unit of work, eager-load relationships (`selectinload`): lazy loading raises
  `MissingGreenlet` in async code. See the python-sqlalchemy skill.
- **LLM SDKs**: use the async client (`AsyncAnthropic`), set a timeout and
  `max_retries`, and bound parallel calls with a semaphore sized to your rate
  limit. See the python-llm-apps skill.
- **Django**: async views need async ORM methods (`aget`, `acreate`, `async for`)
  or `sync_to_async`; don't mix sync ORM calls into async views.

## Testing

- `pytest-asyncio` (or `anyio`'s pytest plugin) and `async def test_...`.
- Inject the clock and the client: fakes instead of `asyncio.sleep` in tests.
  Use `httpx.MockTransport` for HTTP.
- Test the unhappy paths: a timeout fires (`asyncio.timeout(0.01)` around a
  fake that waits), cancellation runs cleanup, one failing task cancels its
  siblings, the semaphore really caps concurrency (count in-flight calls).
- Run with `PYTHONASYNCIODEBUG=1` (or `asyncio.run(..., debug=True)`) in CI to
  log coroutines that were never awaited and slow callbacks that block the loop.

## Checklist

- [ ] Async only where there is concurrent I/O; one style per call path.
- [ ] No blocking calls in `async def`; `to_thread` for unavoidable sync work.
- [ ] Concurrent work in a `TaskGroup`; no dropped tasks.
- [ ] Deadlines on every network operation and on the whole batch.
- [ ] `CancelledError` always re-raised; cleanup in `finally`.
- [ ] Fan-out bounded by a semaphore or a sized queue.
- [ ] Shared clients created and closed in the lifespan; sessions per task.
- [ ] Tests for timeout, cancellation and failure paths.

## Finding codes (framework_check)

| Code | Problem | Fix |
|---|---|---|
| PCF501 | Blocking call (`time.sleep`, `requests`, `subprocess.run`...) in `async def` | Async equivalent, or `await asyncio.to_thread(...)` |
| PCF502 | `asyncio.create_task(...)` result dropped | `TaskGroup`, or keep the task in a set |
| PCF503 | `except CancelledError` without re-raising | Clean up, then bare `raise`; prefer `finally` |
| PCF504 | `asyncio.get_event_loop()` | `asyncio.run(main())`; `get_running_loop()` inside coroutines |
| PCF505 | `requests` call without `timeout=` | `timeout=(connect, read)` from settings |

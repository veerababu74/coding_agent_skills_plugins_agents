# Async patterns

Recipes for the python-async skill. Python 3.11+ (TaskGroup, `asyncio.timeout`,
`except*`).

## Entry point

```python
import asyncio


async def main() -> None:
    settings = Settings()
    async with httpx.AsyncClient(timeout=settings.http_timeout) as client:
        await run(client, settings)


if __name__ == "__main__":
    asyncio.run(main())  # owns the loop; Ctrl+C cancels main() and runs cleanup
```

## Worker pool over a bounded queue

Use when inputs arrive over time or there are too many to create one task each.

```python
async def process_all(items: AsyncIterable[Item], workers: int = 8) -> None:
    queue: asyncio.Queue[Item] = asyncio.Queue(maxsize=workers * 2)  # back-pressure

    async def worker() -> None:
        while True:
            item = await queue.get()
            try:
                await handle(item)
            except Exception:
                logger.exception("item failed", extra={"item_id": item.id})
            finally:
                queue.task_done()

    async with asyncio.TaskGroup() as tg:
        pool = [tg.create_task(worker()) for _ in range(workers)]
        async for item in items:
            await queue.put(item)  # waits when workers fall behind
        await queue.join()
        for task in pool:
            task.cancel()
```

## Retry with backoff and a deadline

```python
async def with_retries(call: Callable[[], Awaitable[T]], attempts: int = 3) -> T:
    """Retry transient errors with jittered exponential backoff."""
    for attempt in range(1, attempts + 1):
        try:
            async with asyncio.timeout(10):
                return await call()
        except (TimeoutError, httpx.TransportError):
            if attempt == attempts:
                raise
            await asyncio.sleep(min(2**attempt, 30) * random.uniform(0.5, 1.5))
    raise AssertionError("unreachable")
```

Prefer the SDK's own retries (`max_retries` on Anthropic/OpenAI/httpx
transports) or `tenacity` when they fit; don't stack two retry layers.

## Rate limiting

A semaphore caps concurrency; a rate limit caps requests per second. For a
provider limit, combine a semaphore with a token bucket, or use the provider
SDK's retry-after handling and keep the semaphore small.

```python
class RateLimiter:
    """At most ``rate`` acquisitions per second, shared by all tasks."""

    def __init__(self, rate: float) -> None:
        self._interval = 1 / rate
        self._lock = asyncio.Lock()
        self._next = 0.0

    async def __aenter__(self) -> None:
        async with self._lock:
            loop = asyncio.get_running_loop()
            wait = self._next - loop.time()
            if wait > 0:
                await asyncio.sleep(wait)
            self._next = max(self._next, loop.time()) + self._interval

    async def __aexit__(self, *exc: object) -> None:
        return None
```

## Calling sync code from async, and async from sync

| From | To | Use |
|---|---|---|
| async | blocking sync function | `await asyncio.to_thread(func, *args)` |
| async | CPU-heavy function | `await loop.run_in_executor(process_pool, func, *args)` |
| sync (no loop running) | coroutine | `asyncio.run(coro())` once, at the top |
| sync thread (loop running elsewhere) | coroutine | `asyncio.run_coroutine_threadsafe(coro(), loop).result(timeout)` |

## Graceful shutdown of a service

```python
async def serve() -> None:
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, stop.set)  # Unix only

    async with asyncio.TaskGroup() as tg:
        consumer = tg.create_task(consume_forever())
        await stop.wait()
        consumer.cancel()  # consume_forever cleans up in finally and re-raises
```

## Async SQLAlchemy

```python
engine = create_async_engine(settings.database_url, pool_size=10, pool_pre_ping=True)
Session = async_sessionmaker(engine, expire_on_commit=False)


async def place_order(command: PlaceOrder) -> OrderId:
    async with Session() as session, session.begin():  # commit or roll back
        order = Order.from_command(command)
        session.add(order)
    return order.id
```

- Concurrent queries need separate sessions; an `AsyncSession` is not safe to
  share across tasks.
- Load relationships eagerly (`selectinload`) or use `AsyncAttrs` with
  `await obj.awaitable_attrs.lines`.
- `await engine.dispose()` at shutdown.

## Testing async code

```python
import httpx
import pytest


@pytest.mark.asyncio
async def test_fetch_all_caps_concurrency() -> None:
    in_flight = peak = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal in_flight, peak
        in_flight += 1
        peak = max(peak, in_flight)
        await asyncio.sleep(0)
        in_flight -= 1
        return httpx.Response(200, content=b"ok")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        await fetch_all(client, [f"https://x/{i}" for i in range(50)], limit=5)

    assert peak <= 5


@pytest.mark.asyncio
async def test_slow_call_times_out() -> None:
    async def never() -> None:
        await asyncio.Event().wait()

    with pytest.raises(TimeoutError):
        async with asyncio.timeout(0.01):
            await never()
```

## Common errors and what they mean

| Error | Cause | Fix |
|---|---|---|
| `RuntimeWarning: coroutine ... was never awaited` | Called an async function without `await` | `await` it, or start it in a TaskGroup |
| `RuntimeError: asyncio.run() cannot be called from a running event loop` | `asyncio.run` inside async code (or Jupyter) | `await` the coroutine instead |
| `Task was destroyed but it is pending!` | Task dropped or loop closed before it finished | Keep a reference; await or cancel before exit |
| `MissingGreenlet` (SQLAlchemy) | Lazy load in async code | `selectinload(...)` or `awaitable_attrs` |
| Requests pile up, p99 latency explodes | A blocking call in a coroutine | Find it with `PYTHONASYNCIODEBUG=1` slow-callback logs |

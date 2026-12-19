---
type: llm
weight: 3
---

Uses an async HTTP client (httpx.AsyncClient or aiohttp), never requests or time.sleep inside async code. Concurrency is bounded to 20 (Semaphore or a worker pool). Tasks are owned (asyncio.TaskGroup, or gather over awaited coroutines), never a dropped create_task. There is a timeout on requests or on the whole batch. Cancellation is not swallowed (no except CancelledError without raise, no bare except). The client is shared or created once, not one per URL.

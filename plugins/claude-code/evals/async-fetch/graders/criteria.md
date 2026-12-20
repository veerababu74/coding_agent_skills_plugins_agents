---
type: llm
weight: 2
---

Judge the code shown in the reply. Pass if all, or all but one, of these hold: one shared async client with connection limits (not a client per URL); concurrency capped at 20 with a semaphore or worker pool; tasks owned by asyncio.TaskGroup (not dropped create_task, and not gather(return_exceptions=True) with an unchecked list); a deadline per request and for the whole batch; cancellation propagates (no bare except, no swallowed CancelledError); per-URL failures are reported explicitly (a result type or a raised error); and tests cover a failure path such as a timeout, an HTTP error, or the concurrency cap.

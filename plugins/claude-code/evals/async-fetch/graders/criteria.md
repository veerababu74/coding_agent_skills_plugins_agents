---
type: llm
weight: 3
---

Judge the download.py code shown in the reply. Pass when most of these hold: async HTTP client shared across calls (not one client per URL); concurrency capped at 20; tasks owned by a TaskGroup or awaited gather (no dropped create_task); timeouts on requests or the batch; cancellation not swallowed (no bare except, no except CancelledError without raise); a clear choice for what happens when one URL fails.

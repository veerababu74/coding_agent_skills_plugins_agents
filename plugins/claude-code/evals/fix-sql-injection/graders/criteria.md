---
type: llm
weight: 3
---

The fix uses a parameterised query (placeholder plus parameters), never string concatenation or f-strings in SQL, and names the SQL injection risk. The connection is closed or managed (context manager or injected connection). It adds type hints and selects explicit columns instead of SELECT *. It suggests or includes a test, for example one showing that a name like "x' OR '1'='1" returns no rows.

---
type: llm
weight: 3
---

Judge the fixed code shown in the reply. Pass when most of these hold: a parameterised query (placeholder plus parameters) and the SQL injection risk is named; the connection is managed (context manager, closed, or injected) instead of opened per call and leaked; type hints; explicit columns instead of SELECT * (or a stated reason to keep it); a test or test idea showing an input like x' OR '1'='1 returns nothing.

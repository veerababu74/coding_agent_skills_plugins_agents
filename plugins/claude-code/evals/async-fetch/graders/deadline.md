---
type: regex
pattern: 'asyncio\.timeout\(|timeout\s*='
match: contains
target:
  source: file
  path: src/fetcher/download.py
---

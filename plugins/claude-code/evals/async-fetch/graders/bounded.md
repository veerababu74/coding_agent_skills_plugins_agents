---
type: regex
pattern: 'Semaphore|Queue\(|max_connections\s*=\s*20|limit'
match: contains
target:
  source: file
  path: src/fetcher/download.py
---

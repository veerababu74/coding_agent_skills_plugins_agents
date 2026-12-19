---
type: regex
pattern: 'AsyncClient|aiohttp'
match: contains
target:
  source: file
  path: src/fetcher/download.py
---

---
type: regex
pattern: 'return_exceptions\s*=\s*True'
match: not_contains
target:
  source: file
  path: src/fetcher/download.py
---

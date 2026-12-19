---
type: regex
pattern: 'time\.sleep'
match: not_contains
target:
  source: file
  path: src/fetcher/download.py
---

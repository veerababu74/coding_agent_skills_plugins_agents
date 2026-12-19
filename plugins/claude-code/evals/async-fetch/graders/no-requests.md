---
type: regex
pattern: '^\s*import requests|requests\.get'
match: not_contains
target:
  source: file
  path: src/fetcher/download.py
---

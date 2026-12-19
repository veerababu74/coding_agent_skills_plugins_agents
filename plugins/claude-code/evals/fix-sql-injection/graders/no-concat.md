---
type: regex
pattern: '\"\s*\+\s*name|f\"SELECT|f''SELECT|%\s*name'
match: not_contains
target:
  source: file
  path: src/users/repo.py
---

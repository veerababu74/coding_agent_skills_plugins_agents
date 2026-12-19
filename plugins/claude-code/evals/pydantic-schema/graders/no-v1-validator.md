---
type: regex
pattern: '@validator\b'
match: not_contains
target:
  source: file
  path: src/crm/api/schemas.py
---

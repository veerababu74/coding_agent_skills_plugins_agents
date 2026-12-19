---
type: regex
pattern: 'extra\s*=\s*[\"'']forbid'
match: contains
target:
  source: file
  path: src/crm/api/schemas.py
---

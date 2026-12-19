---
type: regex
pattern: 'timezone\s*=\s*True'
match: contains
target:
  source: file
  path: src/shop/models.py
---

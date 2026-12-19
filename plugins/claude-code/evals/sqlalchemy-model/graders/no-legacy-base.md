---
type: regex
pattern: 'declarative_base\('
match: not_contains
target:
  source: file
  path: src/shop/models.py
---

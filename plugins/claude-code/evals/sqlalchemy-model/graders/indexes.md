---
type: regex
pattern: 'index\s*=\s*True|Index\('
match: contains
target:
  source: file
  path: src/shop/models.py
---

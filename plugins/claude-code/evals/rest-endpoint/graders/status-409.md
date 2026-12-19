---
type: regex
pattern: '409|HTTP_409_CONFLICT'
match: contains
target:
  source: file
  path: src/catalog/interfaces/api/products.py
---

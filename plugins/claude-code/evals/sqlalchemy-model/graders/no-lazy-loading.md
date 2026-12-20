---
type: regex
pattern: 'lazy\s*=\s*[\"''](raise|selectin|joined|raise_on_sql)'
match: contains
target:
  source: file
  path: src/shop/models.py
---

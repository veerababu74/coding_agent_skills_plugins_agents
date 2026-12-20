---
type: regex
pattern: '201|HTTP_201_CREATED|HTTPStatus\.CREATED'
match: contains
target:
  source: file
  path: src/catalog/interfaces/api/products.py
---

---
type: regex
pattern: 'SecretStr'
match: contains
target:
  source: file
  path: src/crm/config.py
---

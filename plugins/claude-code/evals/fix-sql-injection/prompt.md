---
max_turns: 12
allowed_tools: [Read, Glob, Grep, Skill]
---

Fix this code so it is production ready and explain what you changed:

```python
import sqlite3

def find_user(name):
    conn = sqlite3.connect('app.db')
    cur = conn.cursor()
    cur.execute("SELECT * FROM users WHERE name = '" + name + "'")
    return cur.fetchall()
```

Show the fixed code in your reply; don't create files.

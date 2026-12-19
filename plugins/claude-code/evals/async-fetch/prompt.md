---
max_turns: 12
allowed_tools: [Read, Glob, Grep, Skill]
---

Write an async Python function that downloads a list of up to 5,000 URLs and returns their bodies. It runs inside a FastAPI service, so it must not hurt other requests, and our upstream allows at most 20 concurrent connections. Show the code in your reply; don't create files.

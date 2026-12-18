---
name: python-security
description: Write and fix secure Python code and REST APIs - authentication and authorization, input validation, SQL/command/template injection, password hashing, JWT, CORS/CSRF, secrets handling, safe logging, SSRF, file uploads, and secure FastAPI/Flask/Django settings - following OWASP API Security Top 10. Use when writing or changing auth, user input handling, database queries, file or network access, crypto, configuration, or when fixing findings from security_check (PCS codes), ruff S rules, or a security review.
---

# Secure Python by Default

Security is a property of every function that touches input, identity,
storage, the network or secrets. Apply these rules as you write; the hooks
check them after every edit (`security_check` PCS codes + ruff `S` rules).

## The rules

1. **Validate at the edge.** Every external input (body, query, headers,
   files, env, messages) is parsed into a typed schema with limits
   (lengths, ranges, enums, `extra="forbid"`). The domain receives only
   validated value objects.
2. **Authorize every object access (OWASP API1).** Load records scoped to
   the caller (`repo.get_for_owner(id, user.id)`), never `get(id)` then
   forget to check. Return 404 (not 403) for other users' objects.
3. **Never build queries/commands from strings.** Bound parameters for SQL
   (PCS106), argument lists for subprocesses (no `shell=True`), the
   template engine's escaping for HTML (PCS105).
4. **Expose explicit fields (API3).** Input and output schemas list their
   fields; never `fields = "__all__"` (PCS109) or `**request.json` into a
   model; server-owned fields (`id`, `owner_id`, `role`, `price`) are
   read-only.
5. **Passwords: argon2id or bcrypt** (PCS107), never md5/sha*/plain.
   Compare secrets with `hmac.compare_digest` (PCS108). Generate tokens with
   `secrets` (PCS111).
6. **JWT: verify signature, pin algorithms, check `exp`/`aud`/`iss`** (PCS102).
   Keep tokens short-lived.
7. **Secrets come from the environment / a secret manager** via typed
   settings (`SecretStr`), never source code. Never log them (PCS110);
   keep `RedactingFilter` installed.
8. **Fail closed, leak nothing.** Errors to clients are generic
   problem+json with a request id; details go to logs (PCS112). Catch
   specific exceptions.
9. **Lock down the framework.** CORS: explicit origins (PCS101). Django:
   `DEBUG=False`, explicit `ALLOWED_HOSTS` (PCS103), CSRF on (PCS104),
   secure cookies, HSTS. Request size and rate limits on public endpoints.
10. **Outbound requests: timeouts always; allow-list hosts for any URL
    that comes from users (SSRF).**
11. **Files: never trust names or types.** Generate storage names, check
    size and content type, store outside the web root, resolve paths and
    verify they stay inside the base directory.
12. **Unsafe deserialization is code execution.** No `pickle`/`marshal`/
    `yaml.load`/`eval` on untrusted data: `json`, `yaml.safe_load`, Pydantic.
13. **Dependencies are code you ship.** Current versions, no known
    vulnerabilities (python-dependencies skill).

## Fixing a finding

| Code | Fix |
|---|---|
| PCS101 | `allow_origins=settings.cors_origins` (explicit list) |
| PCS102 | `jwt.decode(token, key, algorithms=["RS256"], audience=AUD, issuer=ISS)` |
| PCS103 | `DEBUG = env.bool("DEBUG", False)`; `ALLOWED_HOSTS = env.list("ALLOWED_HOSTS")` |
| PCS104 | Remove `csrf_exempt`; webhooks: verify the provider's signature instead |
| PCS105 | `format_html("<b>{}</b>", value)` / let the template escape |
| PCS106 | `cur.execute("... WHERE id = %s", (id,))`; SQLAlchemy `select(...).where(T.id == id)` |
| PCS107 | `argon2.PasswordHasher().hash(pw)` / `.verify(hash, pw)` |
| PCS108 | `hmac.compare_digest(a, b)` |
| PCS109 | `fields = ("id", "email", ...)`, `read_only_fields = ("id", "owner")` |
| PCS110 | log `user_id`, never the secret |
| PCS111 | `secrets.token_urlsafe(32)`, `secrets.randbelow(10**6)` |
| PCS112 | `logger.exception(...)`; raise a domain error mapped to a generic problem |
| S-codes | ruff's bandit rules: see the rule's docs (`ruff rule S608`) |

`# security: ignore[PCSxxx] <reason>` only for a verified false positive,
with the reason a reviewer can check. Code for each pattern:
[references/secure-patterns.md](references/secure-patterns.md).

## Before you finish

- [ ] `python3 <hooks-dir>/security_check.py src` and `ruff check --select S .` clean
- [ ] Every new endpoint: authn, object-level authz, input schema, output schema, rate limit decision
- [ ] Tests for the security behaviour: 401 without token, 404 for another user's object, 422 for invalid/extra fields
- [ ] No secrets in code, tests fixtures that look real, or logs
- [ ] For auth, payment or upload code: ask the `security-auditor` agent for a review

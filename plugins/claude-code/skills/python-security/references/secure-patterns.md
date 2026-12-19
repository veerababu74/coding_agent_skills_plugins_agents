# Secure patterns (copy, then adapt)

Each block is self-contained and was run against current releases of the
libraries named. Look up current versions before adding a library
(python-dependencies skill).

## Passwords (argon2-cffi)

```python
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError


class Argon2PasswordHasher:
    """Implements the domain's ``PasswordHasher`` Protocol with argon2id."""

    def __init__(self) -> None:
        self._hasher = PasswordHasher()  # argon2id, library-tuned defaults

    def hash(self, password: str) -> str:
        return self._hasher.hash(password)

    def verify(self, stored_hash: str, password: str) -> bool:
        try:
            return self._hasher.verify(stored_hash, password)
        except VerifyMismatchError:
            return False

    def needs_rehash(self, stored_hash: str) -> bool:
        """True after parameters were raised: re-hash on the next successful login."""
        return self._hasher.check_needs_rehash(stored_hash)
```

## Tokens and secret comparison

```python
import hmac
import secrets

api_key = secrets.token_urlsafe(32)  # never random.*
otp = f"{secrets.randbelow(10**6):06d}"


def is_valid_signature(received: str, expected: str) -> bool:
    return hmac.compare_digest(received.encode(), expected.encode())
```

Store API keys hashed (`hashlib.sha256(key)` is fine *for random keys*, not
for passwords) and show the key once.

## JWT (PyJWT)

```python
import jwt


class JwtVerifier:
    def __init__(self, public_key: str, audience: str, issuer: str) -> None:
        self._key, self._audience, self._issuer = public_key, audience, issuer

    def claims(self, token: str) -> dict[str, object]:
        """Raises ``jwt.InvalidTokenError`` (map it to 401) for any bad token."""
        return jwt.decode(
            token,
            self._key,
            algorithms=["RS256"],  # pinned: never from the token header
            audience=self._audience,
            issuer=self._issuer,
            options={"require": ["exp", "iat", "sub"]},
            leeway=30,
        )
```

## SQL

```python
# DB-API (psycopg, sqlite3, ...): placeholders, values separately
cur.execute("SELECT id, email FROM users WHERE email = %s", (email,))

# SQLAlchemy 2.x: expressions, or text() with bound params
stmt = select(User).where(User.email == email)
session.execute(text("SELECT id FROM users WHERE email = :email"), {"email": email})

# Dynamic column/sort names can't be parameters: map from an allow-list
SORTABLE = {"created": User.created_at, "email": User.email}
stmt = select(User).order_by(SORTABLE.get(sort_key, User.created_at))
```

## Object-level authorization (OWASP API1)

```python
class InvoiceQueries:
    def __init__(self, invoices: InvoiceRepository) -> None:
        self._invoices = invoices

    def get(self, invoice_id: InvoiceId, caller: UserId) -> Invoice:
        invoice = self._invoices.get_for_owner(invoice_id, owner=caller)
        if invoice is None:
            raise InvoiceNotFound(invoice_id)  # 404 also for other users' invoices
        return invoice
```

## Input and output schemas (mass assignment, API3)

```python
from pydantic import BaseModel, ConfigDict, EmailStr, Field


class UserUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")  # unknown fields -> 422
    display_name: str = Field(min_length=1, max_length=80)
    email: EmailStr | None = None  # no role, no is_admin


class UserOut(BaseModel):
    id: int
    display_name: str  # no password_hash
```

## CORS (FastAPI / Starlette)

```python
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,  # e.g. ["https://app.example.com"]
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
)
```

## Django production settings

```python
DEBUG = env.bool("DJANGO_DEBUG", default=False)
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS")
SECRET_KEY = env.str("DJANGO_SECRET_KEY")
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = 31_536_000
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")  # only behind a trusted proxy
```

Run `python manage.py check --deploy` in CI.

## Outbound HTTP and SSRF

```python
from urllib.parse import urlsplit

import httpx

ALLOWED_WEBHOOK_HOSTS = frozenset({"hooks.slack.com", "api.partner.example"})


def post_webhook(client: httpx.Client, url: str, payload: dict[str, object]) -> None:
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.hostname not in ALLOWED_WEBHOOK_HOSTS:
        raise ValueError("webhook host not allowed")
    client.post(url, json=payload, timeout=5.0, follow_redirects=False)
```

## File paths and uploads

```python
import uuid
from pathlib import Path

MAX_UPLOAD_BYTES = 5 * 1024 * 1024
ALLOWED_TYPES = {"image/png": ".png", "image/jpeg": ".jpg"}


def safe_child(base: Path, user_supplied: str) -> Path:
    """Resolve ``user_supplied`` under ``base``; reject ``../`` escapes and symlinks out."""
    target = (base / user_supplied).resolve()
    if not target.is_relative_to(base.resolve()):
        raise PermissionError("path escapes the base directory")
    return target


def storage_name(content_type: str, size: int) -> str:
    if size > MAX_UPLOAD_BYTES or content_type not in ALLOWED_TYPES:
        raise ValueError("unsupported upload")
    return f"{uuid.uuid4().hex}{ALLOWED_TYPES[content_type]}"  # never the client's filename
```

## Subprocesses

```python
subprocess.run(["git", "log", "--oneline", ref], check=True, capture_output=True, timeout=30)
# not: subprocess.run(f"git log {ref}", shell=True)
```

## Errors that leak nothing

```python
try:
    receipt = gateway.charge(order)
except GatewayError as exc:
    logger.exception("payment failed", extra={"order_id": order.id})
    raise PaymentFailed(order.id) from exc  # mapped to a generic 502 problem+json
```

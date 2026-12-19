---
name: python-pydantic
description: Use Pydantic v2 the production way in Python - where models belong (boundaries, not the domain core), ConfigDict (extra="forbid", frozen, aliases), reusable Annotated types and constraints, field and model validators, serialization (model_dump mode="json", computed_field, field_serializer), discriminated unions, TypeAdapter, from_attributes for ORM rows, pydantic-settings (env prefix, nested settings, SecretStr, frozen), LLM structured-output schemas, performance, testing, and v1 to v2 migration. Use when writing or reviewing Pydantic models, request/response schemas, settings, or structured LLM outputs, or fixing PCF2xx findings.
---

# Pydantic v2

Pydantic turns untrusted input into typed, valid objects, and objects back
into JSON. Use it **at the edges**: HTTP requests and responses, settings,
messages from queues, files, and LLM outputs. Business logic receives
already-valid values.

Reference: `examples/agent-frameworks/src/ticket_triage/infrastructure/schemas.py`
(LLM output contract), `examples/agent-frameworks/src/ticket_triage/config.py`
(settings), `examples/order-pricing/src/order_pricing/interfaces/api/schemas.py`
(API schemas). More patterns and the v1 to v2 table:
`references/pydantic-patterns.md`.

## Where Pydantic belongs

| Layer | Use | Why |
|---|---|---|
| Interfaces (API, CLI, consumers) | Request/response schemas | Validation errors become 422s with field paths |
| Configuration | `pydantic-settings` `BaseSettings` | Fail at startup, not on the first request |
| Infrastructure | LLM output schemas, external API payloads, ORM row to schema | Untrusted data is validated where it enters |
| Domain | Plain dataclasses (default) | The core stays framework-free; Pydantic changes don't ripple |

Map schemas to domain objects in one function (`to_domain()`), so the API can
evolve (rename a field, add v2) without touching business code. Small
CRUD services may use Pydantic models throughout; decide once, write it down.

## Models

```python
from decimal import Decimal
from typing import Annotated, Self

from pydantic import AfterValidator, AwareDatetime, BaseModel, ConfigDict, Field, model_validator
from pydantic.alias_generators import to_camel


def _upper_sku(value: str) -> str:
    if not value.isupper():
        raise ValueError("SKU must be upper case")
    return value


Sku = Annotated[str, Field(min_length=3, max_length=32), AfterValidator(_upper_sku)]
Money = Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=2)]


class ApiModel(BaseModel):
    """Base for public schemas: strict about unknown fields, camelCase on the wire."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        alias_generator=to_camel,
        validate_by_name=True,
        validate_by_alias=True,
        serialize_by_alias=True,
    )


class LineIn(ApiModel):
    sku: Sku
    unit_price: Money
    quantity: int = Field(gt=0, le=1000)


class OrderIn(ApiModel):
    customer_id: str = Field(min_length=1, max_length=64)
    lines: list[LineIn] = Field(min_length=1, max_length=100)
    deliver_after: AwareDatetime | None = None
    deliver_before: AwareDatetime | None = None

    @model_validator(mode="after")
    def window_is_ordered(self) -> Self:
        if self.deliver_after and self.deliver_before and self.deliver_after >= self.deliver_before:
            raise ValueError("deliver_after must be before deliver_before")
        return self
```

Rules:

1. **`model_config = ConfigDict(...)`**, never an inner `class Config` (PCF201).
2. **`extra="forbid"` on input schemas** so typos and injected fields fail
   loudly. Use `extra="ignore"` only for payloads you don't own and must
   tolerate (webhooks from a third party).
3. **`frozen=True`** for values passed around after validation.
4. **Constraints in the type**: `Field(gt=0, max_length=...)`, `AwareDatetime`,
   `Decimal` for money, `StrEnum`/`Literal` for closed sets. Bound every string
   and list that comes from outside.
5. **Reusable types with `Annotated`** (`Sku`, `Money`) instead of the same
   validator copied into many models.
6. **Validators**: `@field_validator` (one field; `mode="before"` to
   normalise raw input) and `@model_validator(mode="after")` (cross-field rules,
   returns `Self`). Never `@validator` / `@root_validator` (PCF202). Raise
   `ValueError` with a message a client can act on.
7. **Aliases**: `alias_generator=to_camel` with `validate_by_name` /
   `validate_by_alias` / `serialize_by_alias` (Pydantic 2.11+), not field-by-field
   aliases and not `allow_population_by_field_name` (PCF205).
8. **No logic-heavy models.** Validation and shape only; behaviour lives in
   the domain.

## Validation and serialization

- Parse JSON directly: `Model.model_validate_json(raw_bytes)` (faster than
  `json.loads` then `model_validate`, and errors keep their JSON paths).
- Objects with attributes (ORM rows): `ConfigDict(from_attributes=True)`, then
  `Model.model_validate(row)`. Not `orm_mode`/`from_orm` (PCF203, PCF205).
- Output: `model.model_dump(mode="json")` for JSON-safe dicts (Decimal and
  datetime as strings), `model_dump_json()` for bytes; `exclude_none=True` where
  the contract says so. Never `.dict()` / `.json()` (PCF203).
- Derived output fields: `@computed_field` on a `@property`.
- Custom output format: `@field_serializer("field")`.
- Non-model types (a list of events, a union): `TypeAdapter(list[Event])`,
  created **once at module level** and reused.
- Polymorphic payloads: discriminated unions,
  `Annotated[Card | Transfer, Field(discriminator="kind")]`: one clear error
  instead of one per union member, and faster.
- `ValidationError.errors()` gives `loc`, `type` and `msg` per problem: map them
  to your API error format (RFC 9457 `errors` array); never echo `input` for
  secrets.
- `strict=True` (model or field) when coercion would hide bugs, for example
  between internal services; keep lax mode for human-facing input.

## Settings (`pydantic-settings`)

```python
from pydantic import BaseModel, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class DatabaseSettings(BaseModel):
    url: str = "sqlite:///local.db"
    pool_size: int = Field(default=5, ge=1, le=50)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="APP_", env_nested_delimiter="__", env_file=".env", extra="ignore", frozen=True
    )

    api_key: SecretStr  # required: startup fails without it
    database: DatabaseSettings = DatabaseSettings()  # APP_DATABASE__POOL_SIZE=10
```

- `BaseSettings` comes from `pydantic_settings`, not `pydantic` (PCF204).
- Build settings **once**, in the composition root; pass values (not the
  settings object) to the classes that need them.
- Secrets as `SecretStr` (masked in `repr` and logs); read with
  `get_secret_value()` only where the client is built.
- Validate relationships between settings with a `model_validator`
  ("backend adk needs TRIAGE_ADK_MODEL").
- Tests pass values directly: `Settings(_env_file=None, api_key="test")`.

## LLM structured output

The same model is the schema sent to the model and the validator of its reply:

```python
class TriageOutput(BaseModel):
    """Triage decision for one support ticket."""  # sent to the model

    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)

    category: Category = Field(description="Team that owns the ticket.")
    summary: str = Field(min_length=1, max_length=280, description="One actionable sentence.")
    order_id: str | None = Field(default=None, pattern=r"^[A-Z]{2}-\d{4,}$")
```

- Write the docstring and `description`s **for the model**; they are part of
  the prompt.
- Keep schemas flat and small; enums over free text; optional fields with
  explicit `None` meaning.
- `extra="forbid"` produces `additionalProperties: false`, which strict tool
  modes require.
- Normalise harmless variations in a `mode="before"` validator (`ab-1234` to
  `AB-1234`); reject everything else and treat it as a model failure (retry or
  fallback), never as a crash.

## Performance

- Define models at import time, never inside a function that runs per request.
- Reuse `TypeAdapter` instances; `model_validate_json` over `json.loads`.
- `model_construct()` skips validation: only for data you produced and already
  validated (from your own database), never for input.
- Large lists: validate once with `TypeAdapter(list[Item])` rather than a
  Python loop of `model_validate`.

## Testing

- Table-driven tests: valid inputs round-trip; each invalid input fails with
  the expected `loc` and `type`.
- Snapshot the JSON schema of public models (`model_json_schema()`) so an
  accidental contract change shows up in review.
- Settings tests use `monkeypatch.setenv` and `_env_file=None`.

## Checklist

- [ ] Pydantic at the edges; domain objects mapped in one function.
- [ ] `ConfigDict`; `extra="forbid"` on input; `frozen=True` for values.
- [ ] Constraints and `Annotated` reusable types; bounded strings and lists.
- [ ] `field_validator` / `model_validator`; clear `ValueError` messages.
- [ ] `model_validate_json`, `model_dump(mode="json")`, `from_attributes`.
- [ ] `pydantic_settings.BaseSettings`, `SecretStr`, built once, frozen.
- [ ] LLM schemas written for the model; invalid output handled as a failure.
- [ ] No v1 APIs left (PCF201-PCF205).

## Finding codes (framework_check)

| Code | Problem | Fix |
|---|---|---|
| PCF201 | `class Config:` inside a model | `model_config = ConfigDict(...)` |
| PCF202 | `@validator` / `@root_validator` | `@field_validator` / `@model_validator` |
| PCF203 | v1 methods: `parse_obj`, `parse_raw`, `from_orm`, `.dict()`... | `model_validate`, `model_validate_json`, `model_dump` |
| PCF204 | `from pydantic import BaseSettings` | `from pydantic_settings import BaseSettings` |
| PCF205 | v1 config keys: `orm_mode`, `allow_population_by_field_name`... | `from_attributes`, `validate_by_name`... |

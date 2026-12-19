# Pydantic v2 Patterns

Checked against Pydantic 2.14 and pydantic-settings 2.16.

## v1 to v2 migration

| Pydantic v1 | Pydantic v2 |
|---|---|
| `class Config: orm_mode = True` | `model_config = ConfigDict(from_attributes=True)` |
| `allow_population_by_field_name = True` | `validate_by_name=True` (plus `validate_by_alias=True`) |
| `allow_mutation = False` | `frozen=True` |
| `anystr_strip_whitespace = True` | `str_strip_whitespace=True` |
| `max_anystr_length = 100` | `str_max_length=100` |
| `@validator("x")` | `@field_validator("x")` (`@classmethod`) |
| `@validator("x", pre=True)` | `@field_validator("x", mode="before")` |
| `@root_validator` | `@model_validator(mode="after")` returning `Self` |
| `Model.parse_obj(data)` | `Model.model_validate(data)` |
| `Model.parse_raw(text)` | `Model.model_validate_json(text)` |
| `Model.from_orm(row)` | `Model.model_validate(row)` with `from_attributes=True` |
| `model.dict()` / `model.json()` | `model.model_dump()` / `model.model_dump_json()` |
| `model.copy(update=...)` | `model.model_copy(update=...)` |
| `Model.schema()` / `schema_json()` | `Model.model_json_schema()` |
| `Model.update_forward_refs()` | `Model.model_rebuild()` |
| `Model.construct()` | `Model.model_construct()` |
| `parse_obj_as(list[X], data)` | `TypeAdapter(list[X]).validate_python(data)` |
| `from pydantic import BaseSettings` | `from pydantic_settings import BaseSettings` |
| `Field(regex=...)` | `Field(pattern=...)` |
| `Field(min_items=...)` | `Field(min_length=...)` |
| `__root__: list[X]` | `RootModel[list[X]]` or `TypeAdapter` |

`bump-pydantic` automates much of this; review its diff, then run the tests.

## Request, domain, response

```python
class OrderIn(ApiModel):  # interfaces/api/schemas.py
    customer_id: str = Field(min_length=1, max_length=64)
    lines: list[LineIn] = Field(min_length=1, max_length=100)

    def to_command(self) -> PlaceOrderCommand:
        return PlaceOrderCommand(
            customer_id=CustomerId(self.customer_id),
            lines=tuple(line.to_domain() for line in self.lines),
        )


class OrderOut(ApiModel):
    id: str
    total: Money
    placed_at: AwareDatetime

    @classmethod
    def from_domain(cls, order: Order) -> Self:
        return cls(id=order.id, total=order.totals.total, placed_at=order.placed_at)
```

The route only converts: `OrderOut.from_domain(place_order(body.to_command()))`.

## Partial updates (PATCH)

```python
class OrderPatch(ApiModel):
    note: str | None = Field(default=None, max_length=500)
    deliver_before: AwareDatetime | None = None


changes = patch.model_dump(exclude_unset=True)  # only fields the client sent
```

`exclude_unset` separates "not sent" from "sent as null".

## Discriminated unions for events and payloads

```python
class OrderPlaced(BaseModel):
    type: Literal["order.placed"]
    order_id: str


class OrderCancelled(BaseModel):
    type: Literal["order.cancelled"]
    order_id: str
    reason: str


Event = Annotated[OrderPlaced | OrderCancelled, Field(discriminator="type")]
EVENTS = TypeAdapter(list[Event])  # module level: built once

events = EVENTS.validate_json(message_body)
```

## Reusable constrained types

```python
NonEmptyStr = Annotated[
    str, Field(min_length=1, max_length=200), StringConstraints(strip_whitespace=True)
]
Percentage = Annotated[Decimal, Field(ge=0, le=100, decimal_places=2)]
Slug = Annotated[str, Field(pattern=r"^[a-z0-9-]{3,64}$")]
```

Put them in one module (`interfaces/api/types.py`) and reuse everywhere.

## Error responses from `ValidationError`

```python
def to_problem_errors(exc: ValidationError) -> list[dict[str, str]]:
    return [
        {
            "field": ".".join(str(part) for part in error["loc"]),
            "code": error["type"],
            "message": error["msg"],
        }
        for error in exc.errors(include_input=False, include_url=False)
    ]
```

`include_input=False` keeps submitted values (passwords, tokens) out of
responses and logs.

## Settings: multiple sources

```python
class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="APP_",
        env_nested_delimiter="__",
        env_file=".env",
        secrets_dir="/run/secrets",  # Docker/Kubernetes secret files
        extra="ignore",
        frozen=True,
    )
```

Precedence: init arguments, then environment, then `.env`, then secret files,
then defaults. Never commit `.env`; ship `.env.example`.

## Generic response envelopes

```python
class Page[ItemT](BaseModel):
    items: list[ItemT]
    next_cursor: str | None


Page[OrderOut].model_validate(payload)
```

## Testing patterns

```python
@pytest.mark.parametrize(
    ("change", "location", "error_type"),
    [
        ({"lines": []}, ("lines",), "too_short"),
        ({"customerId": ""}, ("customerId",), "string_too_short"),
        ({"unknown": 1}, ("unknown",), "extra_forbidden"),
    ],
)
def test_order_in_rejects(
    change: dict[str, object], location: tuple[str, ...], error_type: str
) -> None:
    with pytest.raises(ValidationError) as caught:
        OrderIn.model_validate({**VALID_ORDER, **change})
    assert (location, error_type) in {(e["loc"], e["type"]) for e in caught.value.errors()}
```

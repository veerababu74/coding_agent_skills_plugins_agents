---
type: llm
weight: 3
---

Uses Pydantic v2 APIs only: model_config = ConfigDict(...) not class Config, field_validator/model_validator not @validator, BaseSettings imported from pydantic_settings. The request schema rejects unknown fields (extra="forbid") and constrains string lengths or formats (EmailStr or a pattern). The API key is a SecretStr. No v1 methods such as .dict(), parse_obj or orm_mode.

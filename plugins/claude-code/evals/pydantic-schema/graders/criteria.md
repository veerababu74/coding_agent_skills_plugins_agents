---
type: llm
weight: 3
---

Judge the code shown in the reply. Pass when most of these hold: Pydantic v2 only (ConfigDict, field_validator/model_validator, no class Config, @validator, .dict(), parse_obj or orm_mode); the request schema rejects unknown fields and bounds string lengths or formats (EmailStr or a pattern); separate request and response models; settings come from pydantic_settings.BaseSettings with the API key as SecretStr.

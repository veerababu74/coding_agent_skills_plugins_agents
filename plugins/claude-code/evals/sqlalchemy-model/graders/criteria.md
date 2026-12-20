---
type: llm
weight: 2
---

Judge the code shown in the reply. Pass if all, or all but one, of these hold: SQLAlchemy 2.x typed models (DeclarativeBase, Mapped, mapped_column); money as Numeric with Decimal and a timezone-aware placed time; constraints are named through a MetaData naming_convention; the relationship cannot silently lazy-load (lazy="raise" or an explicit eager strategy); the database enforces the rules (check constraints on quantity or prices, a foreign key with ondelete, indexes on lookup columns); and an Alembic migration that creates both tables is included.

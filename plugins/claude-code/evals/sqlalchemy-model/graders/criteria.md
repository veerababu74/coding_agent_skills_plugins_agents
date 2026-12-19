---
type: llm
weight: 3
---

Judge the models.py code shown in the reply. Pass when most of these hold: SQLAlchemy 2.x typed style (DeclarativeBase, Mapped[...], mapped_column); money as Numeric with Decimal; timezone-aware placed time; the relationship avoids accidental lazy loading or N+1 (for example lazy="raise" or selectin) or explains loading; at least one database constraint or index protects the data (foreign key with ondelete, check constraint on quantity or price, unique, index). Fail if it uses Column() without Mapped, declarative_base(), or Float for money.

---
type: llm
weight: 3
---

The models use SQLAlchemy 2.x typed style (DeclarativeBase, Mapped[...], mapped_column), never Column() attributes or declarative_base(). Money columns use Numeric with Decimal, not Float. The placed time is timezone-aware (DateTime(timezone=True)). The relationship avoids silent lazy loading (for example lazy="raise" or an explicit eager-loading note). There is at least one constraint or index that protects data (foreign key with ondelete, check constraint on quantity, unique or index).

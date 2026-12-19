"""Alembic environment: migrations run against ``APP_DATABASE_URL``.

Autogenerate compares the ORM metadata (``Base.metadata``) with the database;
always read the generated script before committing it.
"""

import os
from typing import Any, Literal

from alembic import context
from alembic.autogenerate.api import AutogenContext
from sqlalchemy import Connection, engine_from_config, pool
from sqlalchemy.types import TypeDecorator

from order_pricing.infrastructure.sql.tables import Base

config = context.config
target_metadata = Base.metadata


def database_url() -> str:
    """URL from the environment (or ``-x url=...``), never from a committed file."""
    url = context.get_x_argument(as_dictionary=True).get("url") or os.getenv("APP_DATABASE_URL")
    if not url:
        raise RuntimeError("Set APP_DATABASE_URL (or pass -x url=...) to run migrations")
    return url


def render_item(kind: str, item: Any, context: AutogenContext) -> str | Literal[False]:  # noqa: ANN401, ARG001
    """Write custom column types as their plain SQLAlchemy type.

    Migrations must not import application code: a later refactor of
    ``UtcDateTime`` would otherwise break every old migration.
    """
    if kind == "type" and isinstance(item, TypeDecorator):
        return f"sa.{item.impl!r}"
    return False


def configure(connection: Connection | None = None, url: str | None = None) -> None:
    """Shared options: compare column types, batch mode for SQLite's limited ALTER."""
    dialect_url = url if connection is None else str(connection.engine.url)
    context.configure(
        connection=connection,
        url=url,
        target_metadata=target_metadata,
        compare_type=True,
        render_item=render_item,
        render_as_batch=str(dialect_url).startswith("sqlite"),
        literal_binds=connection is None,
    )


def run_offline() -> None:
    """Emit SQL to stdout (``alembic upgrade head --sql``) for DBA review."""
    configure(url=database_url())
    with context.begin_transaction():
        context.run_migrations()


def run_online() -> None:
    """Apply migrations over a real connection, in one transaction."""
    section = {"sqlalchemy.url": database_url()}
    engine = engine_from_config(section, prefix="sqlalchemy.", poolclass=pool.NullPool)
    with engine.connect() as connection:
        configure(connection=connection)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_offline()
else:
    run_online()

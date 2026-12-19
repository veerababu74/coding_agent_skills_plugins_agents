"""Engine and session factory: created once per process in the composition root."""

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.engine.interfaces import DBAPIConnection
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import ConnectionPoolEntry


def build_engine(url: str, *, pool_size: int = 5, echo: bool = False) -> Engine:
    """An engine with production pool settings (pre-ping, recycle) for server databases."""
    if url.startswith("sqlite"):
        engine = create_engine(url, echo=echo)
        event.listen(engine, "connect", _enable_sqlite_foreign_keys)
        return engine
    return create_engine(
        url,
        echo=echo,
        pool_size=pool_size,
        max_overflow=pool_size,
        pool_pre_ping=True,  # drop dead connections after a database restart or failover
        pool_recycle=1800,  # stay under server and load-balancer idle timeouts
    )


def build_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Sessions that keep loaded values usable after commit (no surprise lazy reloads)."""
    return sessionmaker(engine, expire_on_commit=False)


def _enable_sqlite_foreign_keys(connection: DBAPIConnection, record: ConnectionPoolEntry) -> None:  # noqa: ARG001
    """SQLite ignores foreign keys unless asked, per connection."""
    cursor = connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()

"""SQLAlchemy 2 database engine, SQLite PRAGMA enforcement, and session lifecycle."""

from collections.abc import Generator
from typing import Any

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import settings


class Base(DeclarativeBase):
    """Declarative base class for all ORM models."""


def _configure_sqlite_connection(dbapi_connection: Any, _connection_record: Any) -> None:
    """Configure SQLite foreign keys, busy timeout, and explicit transaction control."""
    dbapi_connection.isolation_level = None
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.execute("PRAGMA busy_timeout=5000")
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.close()


def _begin_sqlite_transaction(conn: Any) -> None:
    """Emit BEGIN (or BEGIN IMMEDIATE when explicitly requested for write transactions)."""
    if conn.get_execution_options().get("sqlite_begin_immediate", False):
        conn.exec_driver_sql("BEGIN IMMEDIATE")
    else:
        conn.exec_driver_sql("BEGIN")


def begin_sqlite_write_tx(db: Session) -> None:
    """Acquire SQLite write lock upfront for short write transactions without blocking readers."""
    bind = db.get_bind()
    if bind.dialect.name == "sqlite" and not db.in_transaction():
        db.connection(execution_options={"sqlite_begin_immediate": True})


def create_engine_from_url(database_url: str) -> Engine:
    """Create a SQLAlchemy engine with dialect-appropriate safety configuration."""
    is_sqlite = database_url.startswith("sqlite")
    connect_args: dict[str, Any] = (
        {"check_same_thread": False, "timeout": 15} if is_sqlite else {}
    )
    db_engine = create_engine(
        database_url,
        connect_args=connect_args,
        pool_pre_ping=not is_sqlite,
    )
    if db_engine.dialect.name == "sqlite":
        event.listen(db_engine, "connect", _configure_sqlite_connection)
        event.listen(db_engine, "begin", _begin_sqlite_transaction)
    return db_engine


engine = create_engine_from_url(settings.database_url)
SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
    expire_on_commit=False,
)


def get_db() -> Generator[Session, None, None]:
    """Provide a synchronous database session per request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

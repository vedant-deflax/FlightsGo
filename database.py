"""
Database connection setup.

Defines:
    - `engine`      : SQLAlchemy engine bound to the PostgreSQL database.
    - `SessionLocal` : Session factory used to create per-request DB sessions.
    - `Base`        : Declarative base class that all ORM models inherit from.
    - `get_db`      : FastAPI dependency that yields a DB session and
                       guarantees it is closed after the request completes.
"""

from collections.abc import Generator

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.config import settings

# `pool_pre_ping` checks connection liveness before using it from the pool,
# which prevents "stale connection" errors after periods of DB inactivity.
engine = create_engine(
    settings.DATABASE_URL,
    pool_pre_ping=True,
    future=True,
)


# SQLite does not enforce FOREIGN KEY constraints unless explicitly told
# to. This project targets PostgreSQL in production (where FKs are always
# enforced), but SQLite is handy for local dev/tests without a running
# Postgres instance - this listener makes SQLite behave consistently with
# production so FK-dependent logic (e.g. blocking deletion of a flight
# that has bookings) is exercised correctly in both environments.
if engine.url.get_backend_name() == "sqlite":

    @event.listens_for(Engine, "connect")
    def _enable_sqlite_foreign_keys(dbapi_connection, connection_record) -> None:  # noqa: ANN001
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


# Each instance of SessionLocal is an independent database session.
# autocommit/autoflush are disabled so we control commits explicitly in
# the service layer, giving us predictable transaction boundaries.
SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
    future=True,
)


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy ORM models (SQLAlchemy 2.0 style)."""

    pass


def get_db() -> Generator:
    """
    FastAPI dependency that provides a database session per request.

    Usage:
        @router.get("/example")
        def endpoint(db: Session = Depends(get_db)):
            ...

    The session is always closed after the request finishes, even if
    an exception is raised, preventing connection leaks.
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

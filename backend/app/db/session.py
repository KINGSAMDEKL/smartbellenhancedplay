"""
Database engine + session management.

Uses a synchronous SQLAlchemy engine (simpler & perfectly adequate for a
single-school deployment). Works transparently with SQLite (dev) and
PostgreSQL (prod) based on settings.DATABASE_URL.
"""
from __future__ import annotations

from collections.abc import Generator

from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings

# SQLite needs check_same_thread=False because FastAPI may touch the
# connection from different threads (e.g. the scheduler).
_connect_args = {"check_same_thread": False} if settings.is_sqlite else {}

engine = create_engine(
    settings.DATABASE_URL,
    connect_args=_connect_args,
    pool_pre_ping=True,
    echo=False,
    future=True,
)

# SQLite concurrency: WAL + busy_timeout so concurrent writers (web,
# scheduler, agent tasks) wait for the lock instead of database-is-locked.
# No-op on Postgres. Runs on every new connection.
if settings.is_sqlite:
    @event.listens_for(engine, 'connect')
    def _sqlite_pragmas(dbapi_connection, connection_record):
        cur = dbapi_connection.cursor()
        try:
            cur.execute('PRAGMA journal_mode=WAL')
            cur.execute('PRAGMA synchronous=NORMAL')
            cur.execute('PRAGMA busy_timeout=5000')
            cur.execute('PRAGMA foreign_keys=ON')
        finally:
            cur.close()


SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
    expire_on_commit=False,
    class_=Session,
)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency that yields a DB session and always closes it."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def session_scope() -> Session:
    """Return a raw session for use outside request scope (scheduler, seed,
    background tasks). Caller is responsible for commit/close."""
    return SessionLocal()

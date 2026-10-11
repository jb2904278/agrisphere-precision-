"""
Database engine and session setup.

In production this points at PostgreSQL (see Sub-Issue 1.1 / the Alembic
migration in alembic/versions/). For local dev and the automated test suite
it falls back to SQLite so the whole story can be exercised without a live
Postgres instance.

FIXES (Story 1 audit):
  - [Load-test fix] The connection pool is now sized explicitly. FastAPI runs
    sync endpoints on a 40-thread pool, so pool_size + max_overflow defaults
    to 40: every worker thread can hold a connection at once, and a burst of
    concurrent ingest requests queues for threads instead of timing out
    waiting for a connection. Tunable via DB_POOL_SIZE / DB_MAX_OVERFLOW /
    DB_POOL_TIMEOUT.
  - A SQLite URL supplied via DATABASE_URL (as the test suite does) now also
    gets check_same_thread=False; previously only the no-URL fallback did.

ADDED (Story 12, Sub-Issue 12.1):
  - SQLite connections run PRAGMA foreign_keys=ON. SQLite ignores foreign
    keys by default, so without this the crop_seasons -> fields FK would be
    enforced on Postgres but silently skipped in dev/tests.
"""
import os
from dotenv import load_dotenv

load_dotenv()

from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker, declarative_base

# Fallback to SQLite for local development and tests
DATABASE_URL = os.getenv("DATABASE_URL") or "sqlite:///./telemetry.db"

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(
    DATABASE_URL,
    connect_args=connect_args,
    pool_pre_ping=True,
    pool_size=int(os.getenv("DB_POOL_SIZE", "20")),
    max_overflow=int(os.getenv("DB_MAX_OVERFLOW", "20")),
    pool_timeout=int(os.getenv("DB_POOL_TIMEOUT", "10")),
)

if engine.dialect.name == "sqlite":
    @event.listens_for(engine, "connect")
    def _enable_sqlite_foreign_keys(dbapi_connection, _record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    """FastAPI dependency: yields a DB session, always closes it after the request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

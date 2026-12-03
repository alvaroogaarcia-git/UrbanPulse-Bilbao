from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Connection, Engine

from .config import get_settings

_engine: Engine | None = None


def get_engine() -> Engine:
    global _engine
    if _engine is None:
        _engine = create_engine(
            get_settings().database_url,
            pool_size=5,
            max_overflow=5,
            pool_pre_ping=True,
        )
    return _engine


@contextmanager
def connect() -> Iterator[Connection]:
    """Read-only style connection (autocommit off, rolled back at exit)."""
    with get_engine().connect() as conn:
        yield conn


@contextmanager
def transaction() -> Iterator[Connection]:
    """Connection inside a transaction, committed on success."""
    with get_engine().begin() as conn:
        yield conn


def ping() -> bool:
    try:
        with connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False

"""Database engine and declarative base for Twiggy Genie."""

from __future__ import annotations

import os
from functools import lru_cache

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session


class Base(DeclarativeBase):
    """Base metadata for application models and Alembic."""


def database_url() -> str:
    """Return the configured SQLAlchemy URL; fail clearly when unset."""
    value = os.getenv("DATABASE_URL")
    if not value:
        raise RuntimeError("DATABASE_URL must be configured before database access")
    return value


@lru_cache(maxsize=1)
def make_engine():
    """Create an engine lazily so health-only startup needs no database."""
    return create_engine(database_url(), pool_pre_ping=True)


def get_db_session():
    """FastAPI dependency yielding one SQLAlchemy session per request."""
    with Session(make_engine()) as session:
        yield session

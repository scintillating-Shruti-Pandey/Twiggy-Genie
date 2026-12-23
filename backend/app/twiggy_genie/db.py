"""Database engine and declarative base for Twiggy Genie."""

from __future__ import annotations

import os

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Base metadata for application models and Alembic."""


def database_url() -> str:
    """Return the configured SQLAlchemy URL; fail clearly when unset."""
    value = os.getenv("DATABASE_URL")
    if not value:
        raise RuntimeError("DATABASE_URL must be configured before database access")
    return value


def make_engine():
    """Create an engine lazily so health-only startup needs no database."""
    return create_engine(database_url(), pool_pre_ping=True)

"""SQLAlchemy declarative base shared by every persistence model.

Conventions:
- ``TIMESTAMPTZ`` for every timestamp (``DateTime(timezone=True)``).
- ``TEXT`` + ``CHECK`` for enumerated kinds instead of PostgreSQL enums, so
  adding a value is an ``ALTER TABLE`` in a migration rather than an enum change.
- Text natural keys for static things (``classroom-1``), ``BIGINT`` identity
  for high-volume rows.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, MetaData
from sqlalchemy.orm import DeclarativeBase

# Deterministic constraint names make Alembic autogenerate diffs stable.
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)
    type_annotation_map = {datetime: DateTime(timezone=True)}

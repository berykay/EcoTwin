"""Alembic environment: connects with the app's DATABASE_URL and compares the
database against ``app.models.Base.metadata`` for ``--autogenerate``."""

from __future__ import annotations

from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, pool

from app.config import DATABASE_URL
from app.models import Base

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata

# Tables that exist in the database but are deliberately not SQLAlchemy models.
# Autogenerate must not propose dropping them.
UNMANAGED_TABLES = {"demo_telemetry"}


def include_name(name, type_, parent_names):
    if type_ == "table":
        return name not in UNMANAGED_TABLES
    if type_ == "index":
        return parent_names.get("table_name") not in UNMANAGED_TABLES
    return True


def _url() -> str:
    # psycopg 3 driver; the app's URL is "postgresql://...", SQLAlchemy needs the dialect suffix.
    return DATABASE_URL.replace("postgresql://", "postgresql+psycopg://", 1)


def run_migrations_offline() -> None:
    """Emit SQL to stdout without a database connection (``alembic upgrade head --sql``)."""
    context.configure(
        url=_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        include_name=include_name,
        compare_type=True,
        compare_server_default=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = create_engine(_url(), poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            include_name=include_name,
            compare_type=True,
            compare_server_default=True,
        )
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()

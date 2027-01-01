from __future__ import annotations

import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, pool

import app.models  # noqa: F401  (registers all tables on Base.metadata)
from app.models.base import Base

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def get_owner_url() -> str:
    """Migrations run with the schema-owner role only.

    The owner credential is supplied through the migration environment and is
    deliberately absent from application runtime settings.
    """
    url = os.environ.get("DWORTH_OWNER_DATABASE_URL", "").strip()
    if not url:
        raise RuntimeError(
            "DWORTH_OWNER_DATABASE_URL must be set for Alembic migrations "
            "(schema-owner credentials are never part of runtime settings)"
        )
    return url


def run_migrations_offline() -> None:
    context.configure(
        url=get_owner_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = create_engine(get_owner_url(), poolclass=pool.NullPool, future=True)
    with engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()

"""Alembic migration environment wired to the app's Settings and Base.

The database URL comes from `app.config.settings` (``.env`` locally, Render's
environment in production) and goes through `app.db.create_db_engine`, so
migrations connect to Neon exactly like the app does.
"""

import asyncio
import sys
from logging.config import fileConfig

from sqlalchemy import pool
from sqlalchemy.engine import Connection

import app.models  # noqa: F401  (registers every model on Base.metadata)
from alembic import context
from app.config import settings
from app.db import Base, create_db_engine, to_psycopg_url

# psycopg's async mode cannot run on Windows' default (Proactor) event loop.
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

# The Alembic Config object, giving access to values in alembic.ini.
config = context.config

# Set up Python logging from the [loggers] sections of alembic.ini.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Autogenerate compares the live database against this metadata.
target_metadata = Base.metadata


def include_name(name: str | None, type_: str, parent_names: dict[str, str | None]) -> bool:
    """Hide LangGraph's checkpoint tables from autogenerate.

    They are in our database but not in our models, so Alembic would think they
    are left over and write a migration that drops them, with every session.

    Args:
        name: Name of the object found in the database.
        type_: ``table``, ``index``, ``column``, ...
        parent_names: Schema and table the object belongs to.

    Returns:
        False for the checkpoint tables, True for everything else.
    """
    return not (type_ == "table" and name is not None and name.startswith("checkpoint"))


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode: print the SQL instead of executing it.

    Only a URL is needed, no live connection.
    """
    url = to_psycopg_url(settings.database_url.get_secret_value()).render_as_string(
        hide_password=False
    )
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    """Configure the migration context on a connection and run the migrations.

    Args:
        connection: A sync-style connection handed over by ``run_sync``.
    """
    context.configure(
        connection=connection, target_metadata=target_metadata, include_name=include_name
    )

    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    """Open an async connection to Neon and run the migrations on it."""
    # Same Neon settings as the app, but NullPool: a one-off CLI command has no
    # use for a connection pool.
    connectable = create_db_engine(
        settings.database_url.get_secret_value(), poolclass=pool.NullPool
    )

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode against the live database."""
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()

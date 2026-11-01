"""Alembic environment for LIKES999.

The database URL is **never** hardcoded in ``alembic.ini``: it is resolved at
run time, in this order:

1. ``-x url=<dsn>`` on the Alembic command line (used by the tests, which point
   at a throwaway file).
2. ``sqlalchemy.url`` in ``alembic.ini`` when it holds a real value.
3. ``app.config.settings.database_url`` (``LIKES999_DATABASE_URL``), the same
   source the application itself uses.

That keeps a single source of truth for the connection string and means a
secret DSN never has to be committed.

SQLite gets ``render_as_batch=True``: SQLite cannot ``ALTER`` most things, so
Alembic emits a copy-and-move batch operation instead. PostgreSQL needs no such
shim. The schema is otherwise written to be portable (partial indexes are
declared for both dialects on the models).
"""

from __future__ import annotations

import os
import sys
from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

# Make ``app`` importable when Alembic is invoked from the backend directory.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.config import settings  # noqa: E402
from app.db import Base  # noqa: E402
from app.migration_support import needs_batch_mode, resolve_database_url  # noqa: E402

config = context.config

if config.config_file_name is not None:
    # ``disable_existing_loggers=False`` keeps the application's loggers alive.
    # Alembic's ini logging section is meant for the CLI; without this flag the
    # default would switch off every logger already configured by the app.
    #
    # Cuando Alembic se ejecuta desde el arranque de la aplicacion (ver
    # ``app.auto_migrations``) el logging ya lo configuro el proceso: volver a
    # aplicar la seccion del ini sustituiria esos handlers a mitad de vida.
    if config.attributes.get("configure_logger", True):
        fileConfig(config.config_file_name, disable_existing_loggers=False)

#: Autogenerate compares the live database against this metadata.
target_metadata = Base.metadata


def _resolve_url() -> str:
    """Return the DSN to migrate, preferring an explicit override."""
    return resolve_database_url(
        override=context.get_x_argument(as_dictionary=True).get("url"),
        configured=config.get_main_option("sqlalchemy.url"),
        default=settings.database_url,
    )


def _is_sqlite(url: str) -> bool:
    return needs_batch_mode(url)


def run_migrations_offline() -> None:
    """Emit SQL to stdout without connecting (``alembic upgrade --sql``)."""
    url = _resolve_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        render_as_batch=_is_sqlite(url),
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations against a live connection."""
    url = _resolve_url()
    section = config.get_section(config.config_ini_section) or {}
    section["sqlalchemy.url"] = url

    connectable = engine_from_config(
        section,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            render_as_batch=_is_sqlite(url),
            compare_type=True,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()

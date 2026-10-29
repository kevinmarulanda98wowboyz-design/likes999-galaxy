"""Pure helpers shared by the Alembic environment.

Kept out of ``alembic/env.py`` because that file is a *script* Alembic execs:
importing it would run a migration. These two functions are the only logic in
the environment worth unit-testing, so they live here where a test can import
them without side effects.
"""

from __future__ import annotations

#: The placeholder ``alembic.ini`` ships instead of a real DSN. Anything with
#: this scheme means "not configured", so resolution falls through to the
#: application settings rather than trying to dial it.
UNSET_MARKER = "driver://unset"


def resolve_database_url(*, override: str | None, configured: str | None, default: str) -> str:
    """Pick the DSN to migrate, most explicit source first.

    Order: an explicit ``-x url=`` argument, then a real ``sqlalchemy.url`` from
    the ini, then the application setting. The ini's placeholder is treated as
    "unset" so a checkout can never accidentally migrate a bogus DSN.
    """
    if override:
        return override
    if configured and not configured.startswith("driver://"):
        return configured
    return default


def is_sqlite(url: str) -> bool:
    """True when the DSN targets SQLite (batch mode / no ``BEGIN IMMEDIATE``)."""
    return url.startswith("sqlite")


def needs_batch_mode(url: str) -> bool:
    """Alias kept explicit at the call site: only SQLite needs batch alters."""
    return is_sqlite(url)

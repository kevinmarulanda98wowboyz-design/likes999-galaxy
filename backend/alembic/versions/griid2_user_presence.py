"""Presencia: users.last_seen_at.

Guarda la ultima senal de actividad para derivar quien esta en linea. No se
guarda un booleano: el estado caduca solo con la ventana de ``app.presence``.

Revision ID: griid2userpresence
Revises: griid2userhandle
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "griid2userpresence"
down_revision = "griid2userhandle"
branch_labels = None
depends_on = None


def _table_names(bind) -> set[str]:
    return set(sa.inspect(bind).get_table_names())


def upgrade() -> None:
    bind = op.get_bind()
    if "users" not in _table_names(bind):
        return
    columns = {column["name"] for column in sa.inspect(bind).get_columns("users")}
    if "last_seen_at" not in columns:
        op.add_column(
            "users",
            sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True),
        )


def downgrade() -> None:
    bind = op.get_bind()
    if "users" not in _table_names(bind):
        return
    columns = {column["name"] for column in sa.inspect(bind).get_columns("users")}
    if "last_seen_at" in columns:
        op.drop_column("users", "last_seen_at")

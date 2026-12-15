"""M131: @ publico editable, separado del correo.

Anade ``users.handle`` y ``users.handle_updated_at`` y el indice unico parcial
que impide dos cuentas con el mismo ``@``. El relleno de cuentas antiguas lo
hace ``init_db`` despues de esta migracion, con una transaccion de datos; aqui
solo se cambia el esquema.

Revision ID: griid2userhandle
Revises: griid2promocore
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "griid2userhandle"
down_revision = "griid2promocore"
branch_labels = None
depends_on = None


def _table_names(bind) -> set[str]:
    return set(sa.inspect(bind).get_table_names())


def upgrade() -> None:
    bind = op.get_bind()
    if "users" not in _table_names(bind):
        return

    columns = {column["name"] for column in sa.inspect(bind).get_columns("users")}
    if "handle" not in columns:
        op.add_column(
            "users",
            sa.Column("handle", sa.String(length=24), nullable=False, server_default=""),
        )
    if "handle_updated_at" not in columns:
        op.add_column(
            "users",
            sa.Column("handle_updated_at", sa.DateTime(timezone=True), nullable=True),
        )

    indexes = {index["name"] for index in sa.inspect(bind).get_indexes("users")}
    if "uq_users_handle" not in indexes:
        op.create_index(
            "uq_users_handle",
            "users",
            ["handle"],
            unique=True,
            sqlite_where=sa.text("handle <> ''"),
            postgresql_where=sa.text("handle <> ''"),
        )


def downgrade() -> None:
    bind = op.get_bind()
    if "users" not in _table_names(bind):
        return
    indexes = {index["name"] for index in sa.inspect(bind).get_indexes("users")}
    if "uq_users_handle" in indexes:
        op.drop_index("uq_users_handle", table_name="users")
    columns = {column["name"] for column in sa.inspect(bind).get_columns("users")}
    if "handle_updated_at" in columns:
        op.drop_column("users", "handle_updated_at")
    if "handle" in columns:
        op.drop_column("users", "handle")

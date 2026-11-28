"""Add the reseller ownership fields introduced by the M115 portal.

Revision ID: griid2apiclients
Revises: griid2operators
Create Date: 2026-11-24 00:00:00.000000

The ORM has carried ``api_clients.owner_user_id`` and
``api_clients.key_issued_at`` since the reseller portal landed, but the
migration chain reflected an older table. This additive revision closes that
pre-existing drift without changing the existing rows.
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "griid2apiclients"
down_revision: Union[str, Sequence[str], None] = "griid2operators"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _columns(bind, table: str) -> set[str]:
    return {column["name"] for column in sa.inspect(bind).get_columns(table)}


def _indexes(bind, table: str) -> set[str]:
    return {index["name"] for index in sa.inspect(bind).get_indexes(table)}


def upgrade() -> None:
    bind = op.get_bind()
    if "api_clients" not in set(sa.inspect(bind).get_table_names()):
        return

    columns = _columns(bind, "api_clients")
    indexes = _indexes(bind, "api_clients")
    with op.batch_alter_table("api_clients") as batch_op:
        if "owner_user_id" not in columns:
            batch_op.add_column(
                sa.Column("owner_user_id", sa.Integer(), nullable=True)
            )
            batch_op.create_foreign_key(
                "fk_api_clients_owner_user_id_users",
                "users",
                ["owner_user_id"],
                ["id"],
            )
        if "key_issued_at" not in columns:
            batch_op.add_column(
                sa.Column("key_issued_at", sa.DateTime(timezone=True), nullable=True)
            )
        if "ix_api_clients_owner_user_id" not in indexes:
            batch_op.create_index(
                "ix_api_clients_owner_user_id",
                ["owner_user_id"],
                unique=False,
            )


def downgrade() -> None:
    bind = op.get_bind()
    if "api_clients" not in set(sa.inspect(bind).get_table_names()):
        return
    columns = _columns(bind, "api_clients")
    indexes = _indexes(bind, "api_clients")
    with op.batch_alter_table("api_clients") as batch_op:
        if "ix_api_clients_owner_user_id" in indexes:
            batch_op.drop_index("ix_api_clients_owner_user_id")
        if "key_issued_at" in columns:
            batch_op.drop_column("key_issued_at")
        if "owner_user_id" in columns:
            batch_op.drop_column("owner_user_id")

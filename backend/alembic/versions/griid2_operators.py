"""Add human administrative operators and operator audit attribution.

Revision ID: griid2operators
Revises: griid2media
Create Date: 2026-11-24 00:00:00.000000

The official brand account remains a normal ``users`` row and keeps no
password. This revision adds a separate identity table for human operators and
an ``operator_id`` on the existing audit ledger. It is additive and idempotent.
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "griid2operators"
down_revision: Union[str, Sequence[str], None] = "griid2media"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _tables(bind) -> set[str]:
    return set(sa.inspect(bind).get_table_names())


def upgrade() -> None:
    bind = op.get_bind()
    names = _tables(bind)

    if "admin_operators" not in names:
        op.create_table(
            "admin_operators",
            sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
            sa.Column("username", sa.String(length=64), nullable=False),
            sa.Column("email", sa.String(length=255), nullable=False, server_default=""),
            sa.Column("display_name", sa.String(length=120), nullable=False, server_default=""),
            sa.Column("password_hash", sa.String(length=255), nullable=False, server_default=""),
            sa.Column("role", sa.String(length=16), nullable=False, server_default="viewer"),
            sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.text("1")),
            sa.Column(
                "must_change_password",
                sa.Boolean(),
                nullable=False,
                server_default=sa.text("0"),
            ),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("password_changed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_by_operator_id", sa.Integer(), nullable=True),
        )
        op.create_index(
            "ix_admin_operators_username",
            "admin_operators",
            ["username"],
            unique=True,
        )
        op.create_index("ix_admin_operators_email", "admin_operators", ["email"])
        op.create_index("ix_admin_operators_role", "admin_operators", ["role"])
        op.create_index("ix_admin_operators_active", "admin_operators", ["active"])

    if "platform_audit" in names:
        columns = {
            column["name"]
            for column in sa.inspect(bind).get_columns("platform_audit")
        }
        if "operator_id" not in columns:
            op.add_column(
                "platform_audit",
                sa.Column("operator_id", sa.Integer(), nullable=True),
            )
            op.create_index(
                "ix_platform_audit_operator_id",
                "platform_audit",
                ["operator_id"],
            )


def downgrade() -> None:
    bind = op.get_bind()
    names = _tables(bind)
    if "platform_audit" in names:
        columns = {
            column["name"]
            for column in sa.inspect(bind).get_columns("platform_audit")
        }
        if "operator_id" in columns:
            op.drop_index("ix_platform_audit_operator_id", table_name="platform_audit")
            op.drop_column("platform_audit", "operator_id")
    if "admin_operators" in names:
        op.drop_table("admin_operators")

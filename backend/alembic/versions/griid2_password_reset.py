"""Recuperación de contraseña por correo

Revision ID: griid2passwordreset
Revises: griid2apiclients
Create Date: 2026-11-27 00:00:00.000000

Solo agrega la tabla de desafíos. No toca usuarios, sesiones, pagos ni datos
existentes. El ``upgrade`` es idempotente para una base que ya la traiga de
``create_all`` o de la migración ligera de ``init_db``.
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "griid2passwordreset"
down_revision: Union[str, Sequence[str], None] = "griid2apiclients"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    if "password_reset_challenges" in set(sa.inspect(bind).get_table_names()):
        return
    op.create_table(
        "password_reset_challenges",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("public_id", sa.String(length=32), nullable=False),
        sa.Column("code_hash", sa.String(length=64), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="5"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("token_hash", sa.String(length=64), nullable=True),
        sa.Column("token_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("send_count", sa.Integer(), nullable=False, server_default="0"),
        sa.CheckConstraint("attempts >= 0", name="ck_password_reset_attempts_non_negative"),
        sa.CheckConstraint("send_count >= 0", name="ck_password_reset_sends_non_negative"),
    )
    op.create_index(
        "ix_password_reset_challenges_user_id",
        "password_reset_challenges",
        ["user_id"],
    )
    op.create_index(
        "ix_password_reset_challenges_public_id",
        "password_reset_challenges",
        ["public_id"],
        unique=True,
    )
    op.create_index(
        "ix_password_reset_challenges_created_at",
        "password_reset_challenges",
        ["created_at"],
    )
    op.create_index(
        "ix_password_reset_challenges_token_hash",
        "password_reset_challenges",
        ["token_hash"],
    )
    op.create_index(
        "ix_password_reset_challenges_consumed_at",
        "password_reset_challenges",
        ["consumed_at"],
    )


def downgrade() -> None:
    bind = op.get_bind()
    if "password_reset_challenges" not in set(sa.inspect(bind).get_table_names()):
        return
    for idx in (
        "ix_password_reset_challenges_consumed_at",
        "ix_password_reset_challenges_token_hash",
        "ix_password_reset_challenges_created_at",
        "ix_password_reset_challenges_public_id",
        "ix_password_reset_challenges_user_id",
    ):
        op.drop_index(idx, table_name="password_reset_challenges")
    op.drop_table("password_reset_challenges")

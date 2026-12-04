"""M1 del Motor GRIID de Promocion: nucleo economico de campanas.

Solo anade: ``promo_campaigns`` (presupuesto y contabilidad de una campana) y
``promo_settlements`` (traza de reserva, liquidacion y reembolso, con clave de
idempotencia unica). No altera ninguna columna existente ni reescribe filas: el
dinero sigue viviendo en ``users.credits_balance`` y ``credit_ledger``.

Revision ID: griid2promocore
Revises: e7b4c2d9a1f0
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "griid2promocore"
down_revision = "e7b4c2d9a1f0"
branch_labels = None
depends_on = None


def _tables(bind) -> set[str]:
    return set(sa.inspect(bind).get_table_names())


def upgrade() -> None:
    bind = op.get_bind()
    names = _tables(bind)

    if "promo_campaigns" not in names:
        op.create_table(
            "promo_campaigns",
            sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
            sa.Column(
                "owner_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False
            ),
            sa.Column("kind", sa.String(length=24), nullable=False),
            sa.Column("status", sa.String(length=24), nullable=False),
            sa.Column("title", sa.String(length=120), nullable=False),
            sa.Column("budget_credits", sa.Integer(), nullable=False),
            sa.Column("reserved_credits", sa.Integer(), nullable=False),
            sa.Column("spent_credits", sa.Integer(), nullable=False),
            sa.Column("refunded_credits", sa.Integer(), nullable=False),
            sa.Column("idempotency_key", sa.String(length=64), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.CheckConstraint("budget_credits >= 0", name="ck_promo_campaigns_budget"),
            sa.CheckConstraint("reserved_credits >= 0", name="ck_promo_campaigns_reserved"),
            sa.CheckConstraint("spent_credits >= 0", name="ck_promo_campaigns_spent"),
            sa.CheckConstraint("refunded_credits >= 0", name="ck_promo_campaigns_refunded"),
        )
        op.create_index(
            "ix_promo_campaigns_owner_user_id", "promo_campaigns", ["owner_user_id"]
        )
        op.create_index("ix_promo_campaigns_status", "promo_campaigns", ["status"])
        op.create_index(
            "uq_promo_campaigns_idempotency",
            "promo_campaigns",
            ["idempotency_key"],
            unique=True,
            sqlite_where=sa.text("idempotency_key != ''"),
            postgresql_where=sa.text("idempotency_key != ''"),
        )

    if "promo_settlements" not in names:
        op.create_table(
            "promo_settlements",
            sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
            sa.Column(
                "campaign_id",
                sa.Integer(),
                sa.ForeignKey("promo_campaigns.id"),
                nullable=False,
            ),
            sa.Column("kind", sa.String(length=16), nullable=False),
            sa.Column("amount", sa.Integer(), nullable=False),
            sa.Column("reason", sa.String(length=32), nullable=False),
            sa.Column("balance_after", sa.Integer(), nullable=False),
            sa.Column(
                "ledger_id",
                sa.Integer(),
                sa.ForeignKey("credit_ledger.id"),
                nullable=True,
            ),
            sa.Column("idempotency_key", sa.String(length=64), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.CheckConstraint("amount > 0", name="ck_promo_settlements_amount"),
        )
        op.create_index(
            "ix_promo_settlements_campaign_id", "promo_settlements", ["campaign_id"]
        )
        op.create_index(
            "uq_promo_settlements_idempotency",
            "promo_settlements",
            ["idempotency_key"],
            unique=True,
            sqlite_where=sa.text("idempotency_key != ''"),
            postgresql_where=sa.text("idempotency_key != ''"),
        )


def downgrade() -> None:
    bind = op.get_bind()
    names = _tables(bind)
    if "promo_settlements" in names:
        op.drop_table("promo_settlements")
    if "promo_campaigns" in names:
        op.drop_table("promo_campaigns")

"""M2: participaciones y eventos de campana.

Aditiva: anade cuatro columnas a ``promo_campaigns`` (con valor por defecto, de
modo que las campanas M1 existentes siguen siendo validas) y crea
``promo_participations`` y ``promo_events``. No borra ni reescribe datos.

Revision ID: griid2_promo_m2
Revises: griid2promocore
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "griid2_promo_m2"
down_revision = "griid2promocore"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("promo_campaigns") as batch:
        batch.add_column(sa.Column("activity", sa.String(24), nullable=False, server_default=""))
        batch.add_column(sa.Column("target_post_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("reward_credits", sa.Integer(), nullable=False, server_default="0"))
        batch.add_column(sa.Column("max_participants", sa.Integer(), nullable=False, server_default="0"))

    op.create_table(
        "promo_participations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("campaign_id", sa.Integer(), sa.ForeignKey("promo_campaigns.id"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("activity", sa.String(24), nullable=False, server_default=""),
        sa.Column("status", sa.String(16), nullable=False, server_default="assigned"),
        sa.Column("evidence_text", sa.String(500), nullable=False, server_default=""),
        sa.Column("evidence_ref", sa.String(255), nullable=False, server_default=""),
        sa.Column("evidence_hash", sa.String(64), nullable=False, server_default=""),
        sa.Column("reward_credits", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("decision_reason", sa.String(32), nullable=False, server_default=""),
        sa.Column("decided_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("idempotency_key", sa.String(64), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("reward_credits >= 0", name="ck_promo_participations_reward"),
    )
    op.create_index("ix_promo_participations_campaign_id", "promo_participations", ["campaign_id"])
    op.create_index("ix_promo_participations_user_id", "promo_participations", ["user_id"])
    op.create_index("ix_promo_participations_status", "promo_participations", ["status"])
    op.create_index("ix_promo_participations_created_at", "promo_participations", ["created_at"])
    op.create_index(
        "uq_promo_participations_pair",
        "promo_participations",
        ["campaign_id", "user_id"],
        unique=True,
    )
    op.create_index(
        "uq_promo_participations_idempotency",
        "promo_participations",
        ["idempotency_key"],
        unique=True,
        sqlite_where=sa.text("idempotency_key != ''"),
        postgresql_where=sa.text("idempotency_key != ''"),
    )

    op.create_table(
        "promo_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("campaign_id", sa.Integer(), sa.ForeignKey("promo_campaigns.id"), nullable=False),
        sa.Column(
            "participation_id",
            sa.Integer(),
            sa.ForeignKey("promo_participations.id"),
            nullable=True,
        ),
        sa.Column("actor_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("kind", sa.String(24), nullable=False, server_default=""),
        sa.Column("detail", sa.String(200), nullable=False, server_default=""),
        sa.Column("dedupe_key", sa.String(96), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_promo_events_campaign_id", "promo_events", ["campaign_id"])
    op.create_index("ix_promo_events_participation_id", "promo_events", ["participation_id"])
    op.create_index("ix_promo_events_kind", "promo_events", ["kind"])
    op.create_index("ix_promo_events_created_at", "promo_events", ["created_at"])
    op.create_index(
        "uq_promo_events_dedupe",
        "promo_events",
        ["dedupe_key"],
        unique=True,
        sqlite_where=sa.text("dedupe_key != ''"),
        postgresql_where=sa.text("dedupe_key != ''"),
    )


def downgrade() -> None:
    op.drop_index("uq_promo_events_dedupe", table_name="promo_events")
    op.drop_index("ix_promo_events_created_at", table_name="promo_events")
    op.drop_index("ix_promo_events_kind", table_name="promo_events")
    op.drop_index("ix_promo_events_participation_id", table_name="promo_events")
    op.drop_index("ix_promo_events_campaign_id", table_name="promo_events")
    op.drop_table("promo_events")

    op.drop_index("uq_promo_participations_idempotency", table_name="promo_participations")
    op.drop_index("uq_promo_participations_pair", table_name="promo_participations")
    op.drop_index("ix_promo_participations_created_at", table_name="promo_participations")
    op.drop_index("ix_promo_participations_status", table_name="promo_participations")
    op.drop_index("ix_promo_participations_user_id", table_name="promo_participations")
    op.drop_index("ix_promo_participations_campaign_id", table_name="promo_participations")
    op.drop_table("promo_participations")

    with op.batch_alter_table("promo_campaigns") as batch:
        batch.drop_column("max_participants")
        batch.drop_column("reward_credits")
        batch.drop_column("target_post_id")
        batch.drop_column("activity")

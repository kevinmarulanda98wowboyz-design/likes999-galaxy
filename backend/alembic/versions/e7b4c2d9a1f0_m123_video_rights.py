"""M123: derechos de autor sobre video propio (declaracion, reclamaciones).

Solo anade: dos columnas de moderacion y la declaracion en publicaciones e
historias, mas las tablas de declaraciones y reclamaciones. No borra ni
reescribe filas existentes: las publicaciones historicas quedan con
``rights_declared_at`` nulo y sin moderar.

Revision ID: e7b4c2d9a1f0
Revises: c1a9f2b7d4e3
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "e7b4c2d9a1f0"
down_revision = "c1a9f2b7d4e3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for table in ("social_posts", "stories"):
        with op.batch_alter_table(table) as batch:
            batch.add_column(sa.Column("rights_declared_at", sa.DateTime(timezone=True), nullable=True))
            batch.add_column(
                sa.Column("audio_muted", sa.Boolean(), nullable=False, server_default=sa.false())
            )
            batch.add_column(
                sa.Column("restricted", sa.Boolean(), nullable=False, server_default=sa.false())
            )

    op.create_table(
        "video_rights_declarations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("target_type", sa.String(16), nullable=False, server_default="post"),
        sa.Column("target_id", sa.Integer(), nullable=False),
        sa.Column("statement_version", sa.String(16), nullable=False, server_default=""),
        sa.Column("accepted", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_video_rights_declarations_user_id", "video_rights_declarations", ["user_id"]
    )
    op.create_index(
        "ix_video_rights_declarations_target_id", "video_rights_declarations", ["target_id"]
    )
    op.create_index(
        "ix_video_rights_declarations_created_at", "video_rights_declarations", ["created_at"]
    )

    op.create_table(
        "copyright_claims",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("target_type", sa.String(16), nullable=False, server_default="post"),
        sa.Column("target_id", sa.Integer(), nullable=False),
        sa.Column("claimant_name", sa.String(120), nullable=False, server_default=""),
        sa.Column("claimant_contact", sa.String(200), nullable=False, server_default=""),
        sa.Column("reason", sa.String(1000), nullable=False, server_default=""),
        sa.Column("good_faith", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("status", sa.String(24), nullable=False, server_default="recibida"),
        sa.Column("resolution_note", sa.String(500), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_copyright_claims_target_id", "copyright_claims", ["target_id"])
    op.create_index("ix_copyright_claims_status", "copyright_claims", ["status"])
    op.create_index("ix_copyright_claims_created_at", "copyright_claims", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_copyright_claims_created_at", table_name="copyright_claims")
    op.drop_index("ix_copyright_claims_status", table_name="copyright_claims")
    op.drop_index("ix_copyright_claims_target_id", table_name="copyright_claims")
    op.drop_table("copyright_claims")

    op.drop_index(
        "ix_video_rights_declarations_created_at", table_name="video_rights_declarations"
    )
    op.drop_index(
        "ix_video_rights_declarations_target_id", table_name="video_rights_declarations"
    )
    op.drop_index(
        "ix_video_rights_declarations_user_id", table_name="video_rights_declarations"
    )
    op.drop_table("video_rights_declarations")

    for table in ("stories", "social_posts"):
        with op.batch_alter_table(table) as batch:
            batch.drop_column("restricted")
            batch.drop_column("audio_muted")
            batch.drop_column("rights_declared_at")

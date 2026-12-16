"""Preferencias por participante para los chats directos.

Archivar, fijar, silenciar y eliminar un chat son decisiones de cada
participante, no de la conversacion completa. Los mensajes no se destruyen:
eliminar solo oculta el chat hasta que llegue un mensaje nuevo.

Revision ID: griid2chatprefs
Revises: griid2chatimage
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "griid2chatprefs"
down_revision = "griid2chatimage"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("conversation_participants") as batch:
        batch.add_column(sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("pinned_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("muted_until", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("hidden_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("conversation_participants") as batch:
        batch.drop_column("hidden_at")
        batch.drop_column("muted_until")
        batch.drop_column("pinned_at")
        batch.drop_column("archived_at")

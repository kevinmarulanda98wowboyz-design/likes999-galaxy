"""Notas de voz en los chats directos y de grupo.

Anade dos columnas a ``chat_messages`` y ``space_messages``. Los mensajes
historicos quedan sin audio y con duracion cero; no se reescribe ninguna fila.

Revision ID: griid2chatvoice
Revises: griid2storylayers
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "griid2chatvoice"
down_revision = "griid2storylayers"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for table in ("chat_messages", "space_messages"):
        with op.batch_alter_table(table) as batch:
            batch.add_column(
                sa.Column("audio_url", sa.String(255), nullable=False, server_default="")
            )
            batch.add_column(
                sa.Column(
                    "audio_duration_ms",
                    sa.Integer(),
                    nullable=False,
                    server_default="0",
                )
            )


def downgrade() -> None:
    for table in ("chat_messages", "space_messages"):
        with op.batch_alter_table(table) as batch:
            batch.drop_column("audio_duration_ms")
            batch.drop_column("audio_url")

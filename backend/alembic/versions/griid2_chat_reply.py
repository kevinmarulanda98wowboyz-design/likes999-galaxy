"""Citas de mensajes en los chats directos y de grupo.

Anade ``reply_to_id`` a ``chat_messages`` y ``space_messages``. Los mensajes
historicos quedan sin cita; no se reescribe ninguna fila.

Revision ID: griid2chatreply
Revises: griid2chatvoice
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "griid2chatreply"
down_revision = "griid2chatvoice"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for table in ("chat_messages", "space_messages"):
        with op.batch_alter_table(table) as batch:
            batch.add_column(sa.Column("reply_to_id", sa.Integer(), nullable=True))


def downgrade() -> None:
    for table in ("chat_messages", "space_messages"):
        with op.batch_alter_table(table) as batch:
            batch.drop_column("reply_to_id")

"""Fotos en los chats directos y de grupo.

Anade ``image_url``, ``image_width`` e ``image_height`` a ``chat_messages`` y
``space_messages``. Los mensajes historicos quedan sin imagen.

Revision ID: griid2chatimage
Revises: griid2chatreply
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "griid2chatimage"
down_revision = "griid2chatreply"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for table in ("chat_messages", "space_messages"):
        with op.batch_alter_table(table) as batch:
            batch.add_column(
                sa.Column("image_url", sa.String(255), nullable=False, server_default="")
            )
            batch.add_column(
                sa.Column(
                    "image_width", sa.Integer(), nullable=False, server_default="0"
                )
            )
            batch.add_column(
                sa.Column(
                    "image_height", sa.Integer(), nullable=False, server_default="0"
                )
            )


def downgrade() -> None:
    for table in ("chat_messages", "space_messages"):
        with op.batch_alter_table(table) as batch:
            batch.drop_column("image_height")
            batch.drop_column("image_width")
            batch.drop_column("image_url")

"""Permite URLs de avatar y portada subidas por el usuario.

Revision ID: griid2media
Revises: griid2spaces
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "griid2media"
down_revision: Union[str, Sequence[str], None] = "griid2spaces"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.alter_column("avatar", existing_type=sa.String(length=32), type_=sa.String(length=255), existing_nullable=False)
        batch.alter_column("cover", existing_type=sa.String(length=32), type_=sa.String(length=255), existing_nullable=False)


def downgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.alter_column("avatar", existing_type=sa.String(length=255), type_=sa.String(length=32), existing_nullable=False)
        batch.alter_column("cover", existing_type=sa.String(length=255), type_=sa.String(length=32), existing_nullable=False)

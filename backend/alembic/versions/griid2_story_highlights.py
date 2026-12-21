"""Historias destacadas y su orden.

Una destacada agrupa historias del mismo autor, incluidas las que ya
caducaron. La tabla de items conserva el orden y permite leer la media desde
la API mientras la destacada siga visible.

Revision ID: griid2storyhighlights
Revises: griid2chatprefs
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "griid2storyhighlights"
down_revision = "griid2chatprefs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    tables = set(sa.inspect(op.get_bind()).get_table_names())
    if "story_highlights" not in tables:
        op.create_table(
            "story_highlights",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("title", sa.String(length=40), nullable=False, server_default=""),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_story_highlights_user_id", "story_highlights", ["user_id"])
        op.create_index("ix_story_highlights_created_at", "story_highlights", ["created_at"])
    if "story_highlight_items" not in tables:
        op.create_table(
            "story_highlight_items",
            sa.Column("highlight_id", sa.Integer(), nullable=False),
            sa.Column("story_id", sa.Integer(), nullable=False),
            sa.Column("position", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("added_at", sa.DateTime(timezone=True), nullable=True),
            sa.ForeignKeyConstraint(["highlight_id"], ["story_highlights.id"]),
            sa.ForeignKeyConstraint(["story_id"], ["stories.id"]),
            sa.PrimaryKeyConstraint("highlight_id", "story_id"),
        )


def downgrade() -> None:
    tables = set(sa.inspect(op.get_bind()).get_table_names())
    if "story_highlight_items" in tables:
        op.drop_table("story_highlight_items")
    if "story_highlights" in tables:
        op.drop_index("ix_story_highlights_created_at", table_name="story_highlights")
        op.drop_index("ix_story_highlights_user_id", table_name="story_highlights")
        op.drop_table("story_highlights")

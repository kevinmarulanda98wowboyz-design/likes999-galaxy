"""GRIID 2.0 groups, clans, memberships and space chat

Revision ID: griid2spaces
Revises: griid2platform
Create Date: 2026-11-23 00:00:00.000000

Additive only: creates the tables used by the new groups/clans module. Every
table is created only when absent, so the migration is safe on a database that
already received the schema from ``Base.metadata.create_all``.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "griid2spaces"
down_revision: Union[str, Sequence[str], None] = "griid2platform"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _tables(bind) -> set[str]:
    return set(sa.inspect(bind).get_table_names())


def upgrade() -> None:
    bind = op.get_bind()
    names = _tables(bind)

    if "community_spaces" not in names:
        op.create_table(
            "community_spaces",
            sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
            sa.Column("kind", sa.String(length=8), nullable=False),
            sa.Column("slug", sa.String(length=80), nullable=False),
            sa.Column("name", sa.String(length=80), nullable=False),
            sa.Column("tag", sa.String(length=8), nullable=False, server_default=""),
            sa.Column("description", sa.String(length=600), nullable=False, server_default=""),
            sa.Column("category", sa.String(length=32), nullable=False, server_default="comunidad"),
            sa.Column("visibility", sa.String(length=12), nullable=False, server_default="public"),
            sa.Column("join_mode", sa.String(length=12), nullable=False, server_default="open"),
            sa.Column("region", sa.String(length=32), nullable=False, server_default=""),
            sa.Column("min_kd", sa.Float(), nullable=False, server_default="0"),
            sa.Column("schedule", sa.String(length=120), nullable=False, server_default=""),
            sa.Column("rules", sa.Text(), nullable=False, server_default=""),
            sa.Column("emblem", sa.String(length=255), nullable=False, server_default=""),
            sa.Column("banner", sa.String(length=255), nullable=False, server_default=""),
            sa.Column("member_limit", sa.Integer(), nullable=False, server_default="150"),
            sa.Column("owner_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
            sa.CheckConstraint("member_limit > 0", name="ck_community_spaces_member_limit"),
        )
        op.create_index("ix_community_spaces_kind", "community_spaces", ["kind"])
        op.create_index("ix_community_spaces_slug", "community_spaces", ["slug"], unique=True)
        op.create_index("ix_community_spaces_name", "community_spaces", ["name"])
        op.create_index("ix_community_spaces_category", "community_spaces", ["category"])
        op.create_index("ix_community_spaces_owner_id", "community_spaces", ["owner_id"])
        op.create_index("ix_community_spaces_created_at", "community_spaces", ["created_at"])
        op.create_index("ix_community_spaces_kind_name", "community_spaces", ["kind", "name"])

    if "space_members" not in names:
        op.create_table(
            "space_members",
            sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
            sa.Column("space_id", sa.Integer(), sa.ForeignKey("community_spaces.id"), nullable=False),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("role", sa.String(length=16), nullable=False, server_default="member"),
            sa.Column("joined_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("invited_by_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("last_read_at", sa.DateTime(timezone=True), nullable=True),
            sa.UniqueConstraint("space_id", "user_id", name="uq_space_members_space_user"),
        )
        op.create_index("ix_space_members_space_id", "space_members", ["space_id"])
        op.create_index("ix_space_members_user_id", "space_members", ["user_id"])
        op.create_index("ix_space_members_role", "space_members", ["role"])
        op.create_index("ix_space_members_joined_at", "space_members", ["joined_at"])

    if "space_applications" not in names:
        op.create_table(
            "space_applications",
            sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
            sa.Column("space_id", sa.Integer(), sa.ForeignKey("community_spaces.id"), nullable=False),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("direction", sa.String(length=8), nullable=False, server_default="request"),
            sa.Column("status", sa.String(length=12), nullable=False, server_default="pending"),
            sa.Column("message", sa.String(length=280), nullable=False, server_default=""),
            sa.Column("created_by_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("resolved_by_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        )
        op.create_index("ix_space_applications_space_id", "space_applications", ["space_id"])
        op.create_index("ix_space_applications_user_id", "space_applications", ["user_id"])
        op.create_index("ix_space_applications_direction", "space_applications", ["direction"])
        op.create_index("ix_space_applications_status", "space_applications", ["status"])
        op.create_index("ix_space_applications_created_at", "space_applications", ["created_at"])
        op.create_index("ix_space_applications_pending", "space_applications", ["space_id", "status", "direction"])

    if "space_posts" not in names:
        op.create_table(
            "space_posts",
            sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
            sa.Column("space_id", sa.Integer(), sa.ForeignKey("community_spaces.id"), nullable=False),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("body", sa.String(length=2000), nullable=False, server_default=""),
            sa.Column("media_url", sa.String(length=255), nullable=False, server_default=""),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        )
        op.create_index("ix_space_posts_space_id", "space_posts", ["space_id"])
        op.create_index("ix_space_posts_user_id", "space_posts", ["user_id"])
        op.create_index("ix_space_posts_created_at", "space_posts", ["created_at"])

    if "space_messages" not in names:
        op.create_table(
            "space_messages",
            sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
            sa.Column("space_id", sa.Integer(), sa.ForeignKey("community_spaces.id"), nullable=False),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("body", sa.String(length=2000), nullable=False, server_default=""),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        )
        op.create_index("ix_space_messages_space_id", "space_messages", ["space_id"])
        op.create_index("ix_space_messages_user_id", "space_messages", ["user_id"])
        op.create_index("ix_space_messages_created_at", "space_messages", ["created_at"])


def downgrade() -> None:
    for table in ("space_messages", "space_posts", "space_applications", "space_members", "community_spaces"):
        op.drop_table(table)

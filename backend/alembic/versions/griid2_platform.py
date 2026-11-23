"""GRIID 2.0 platform modules

Revision ID: griid2platform
Revises: d4f7a2b81c63
Create Date: 2026-11-23 00:00:00.000000

Adds the tables used by the new /v2 API: stories, direct messages, rewards,
tournaments, support tickets, centralized notifications, reports and the
platform audit trail. Existing tables are not modified, so the migration is
safe to run on the current production database before the SPA is enabled.

The upgrade is idempotent: every table is created only when it is absent, which
also keeps ``alembic upgrade head`` working on databases that already received
the tables from ``Base.metadata.create_all``.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "griid2platform"
down_revision: Union[str, Sequence[str], None] = "d4f7a2b81c63"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _tables(bind) -> set[str]:
    return set(sa.inspect(bind).get_table_names())


def upgrade() -> None:
    bind = op.get_bind()
    names = _tables(bind)

    if "stories" not in names:
        op.create_table(
            "stories",
            sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("body", sa.String(length=280), nullable=False, server_default=""),
            sa.Column("media_url", sa.String(length=255), nullable=False, server_default=""),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        )
        op.create_index("ix_stories_user_id", "stories", ["user_id"])
        op.create_index("ix_stories_created_at", "stories", ["created_at"])
        op.create_index("ix_stories_expires_at", "stories", ["expires_at"])

    if "story_views" not in names:
        op.create_table(
            "story_views",
            sa.Column("story_id", sa.Integer(), sa.ForeignKey("stories.id"), primary_key=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), primary_key=True),
            sa.Column("viewed_at", sa.DateTime(timezone=True), nullable=False),
        )

    if "conversations" not in names:
        op.create_table(
            "conversations",
            sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
            sa.Column("direct_key", sa.String(length=64), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_conversations_direct_key", "conversations", ["direct_key"], unique=True)
        op.create_index("ix_conversations_updated_at", "conversations", ["updated_at"])

    if "conversation_participants" not in names:
        op.create_table(
            "conversation_participants",
            sa.Column("conversation_id", sa.Integer(), sa.ForeignKey("conversations.id"), primary_key=True),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), primary_key=True),
            sa.Column("last_read_at", sa.DateTime(timezone=True), nullable=True),
        )

    if "chat_messages" not in names:
        op.create_table(
            "chat_messages",
            sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
            sa.Column("conversation_id", sa.Integer(), sa.ForeignKey("conversations.id"), nullable=False),
            sa.Column("sender_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("body", sa.String(length=2000), nullable=False, server_default=""),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        )
        op.create_index("ix_chat_messages_conversation_id", "chat_messages", ["conversation_id"])
        op.create_index("ix_chat_messages_sender_id", "chat_messages", ["sender_id"])
        op.create_index("ix_chat_messages_created_at", "chat_messages", ["created_at"])

    if "reward_items" not in names:
        op.create_table(
            "reward_items",
            sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
            sa.Column("key", sa.String(length=48), nullable=False),
            sa.Column("name", sa.String(length=80), nullable=False),
            sa.Column("description", sa.String(length=280), nullable=False, server_default=""),
            sa.Column("cost_credits", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("kind", sa.String(length=24), nullable=False, server_default="badge"),
            sa.Column("payload", sa.String(length=120), nullable=False, server_default=""),
            sa.Column("stock", sa.Integer(), nullable=False, server_default="-1"),
            sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.text("1")),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_reward_items_key", "reward_items", ["key"], unique=True)
        op.create_index("ix_reward_items_active", "reward_items", ["active"])

    if "reward_redemptions" not in names:
        op.create_table(
            "reward_redemptions",
            sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("item_id", sa.Integer(), sa.ForeignKey("reward_items.id"), nullable=False),
            sa.Column("cost_credits", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("status", sa.String(length=16), nullable=False, server_default="completed"),
            sa.Column("idempotency_key", sa.String(length=80), nullable=False, server_default=""),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("fulfilled_at", sa.DateTime(timezone=True), nullable=True),
        )
        op.create_index("ix_reward_redemptions_user_id", "reward_redemptions", ["user_id"])
        op.create_index("ix_reward_redemptions_item_id", "reward_redemptions", ["item_id"])
        op.create_index("ix_reward_redemptions_created_at", "reward_redemptions", ["created_at"])
        op.create_index(
            "uq_reward_redemptions_user_key",
            "reward_redemptions",
            ["user_id", "idempotency_key"],
            unique=True,
        )

    if "tournaments" not in names:
        op.create_table(
            "tournaments",
            sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
            sa.Column("slug", sa.String(length=64), nullable=False),
            sa.Column("name", sa.String(length=120), nullable=False),
            sa.Column("description", sa.String(length=1000), nullable=False, server_default=""),
            sa.Column("mode", sa.String(length=32), nullable=False, server_default="squad"),
            sa.Column("max_participants", sa.Integer(), nullable=False, server_default="16"),
            sa.Column("starts_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("status", sa.String(length=16), nullable=False, server_default="draft"),
            sa.Column("created_by_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_tournaments_slug", "tournaments", ["slug"], unique=True)
        op.create_index("ix_tournaments_starts_at", "tournaments", ["starts_at"])
        op.create_index("ix_tournaments_status", "tournaments", ["status"])

    if "tournament_participants" not in names:
        op.create_table(
            "tournament_participants",
            sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
            sa.Column("tournament_id", sa.Integer(), sa.ForeignKey("tournaments.id"), nullable=False),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("team_name", sa.String(length=60), nullable=False, server_default=""),
            sa.Column("status", sa.String(length=16), nullable=False, server_default="registered"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_tournament_participants_tournament_id", "tournament_participants", ["tournament_id"])
        op.create_index("ix_tournament_participants_user_id", "tournament_participants", ["user_id"])
        op.create_index(
            "uq_tournament_participants_pair",
            "tournament_participants",
            ["tournament_id", "user_id"],
            unique=True,
        )

    if "support_tickets" not in names:
        op.create_table(
            "support_tickets",
            sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("subject", sa.String(length=120), nullable=False),
            sa.Column("category", sa.String(length=32), nullable=False, server_default="general"),
            sa.Column("priority", sa.String(length=16), nullable=False, server_default="normal"),
            sa.Column("status", sa.String(length=16), nullable=False, server_default="open"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_support_tickets_user_id", "support_tickets", ["user_id"])
        op.create_index("ix_support_tickets_status", "support_tickets", ["status"])
        op.create_index("ix_support_tickets_created_at", "support_tickets", ["created_at"])

    if "support_messages" not in names:
        op.create_table(
            "support_messages",
            sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
            sa.Column("ticket_id", sa.Integer(), sa.ForeignKey("support_tickets.id"), nullable=False),
            sa.Column("author_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("body", sa.String(length=2000), nullable=False, server_default=""),
            sa.Column("is_staff", sa.Boolean(), nullable=False, server_default=sa.text("0")),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_support_messages_ticket_id", "support_messages", ["ticket_id"])
        op.create_index("ix_support_messages_author_id", "support_messages", ["author_id"])
        op.create_index("ix_support_messages_created_at", "support_messages", ["created_at"])

    if "app_notifications" not in names:
        op.create_table(
            "app_notifications",
            sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("kind", sa.String(length=32), nullable=False, server_default="sistema"),
            sa.Column("title", sa.String(length=120), nullable=False, server_default=""),
            sa.Column("body", sa.String(length=280), nullable=False, server_default=""),
            sa.Column("link", sa.String(length=255), nullable=False, server_default=""),
            sa.Column("actor_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("dedupe_key", sa.String(length=120), nullable=False, server_default=""),
            sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_app_notifications_user_id", "app_notifications", ["user_id"])
        op.create_index("ix_app_notifications_kind", "app_notifications", ["kind"])
        op.create_index("ix_app_notifications_actor_id", "app_notifications", ["actor_id"])
        op.create_index("ix_app_notifications_created_at", "app_notifications", ["created_at"])
        op.create_index(
            "uq_app_notifications_dedupe",
            "app_notifications",
            ["user_id", "dedupe_key"],
            unique=True,
        )

    if "content_reports" not in names:
        op.create_table(
            "content_reports",
            sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
            sa.Column("reporter_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("target_type", sa.String(length=16), nullable=False),
            sa.Column("target_id", sa.Integer(), nullable=False),
            sa.Column("reason", sa.String(length=40), nullable=False, server_default="otro"),
            sa.Column("details", sa.String(length=500), nullable=False, server_default=""),
            sa.Column("status", sa.String(length=16), nullable=False, server_default="open"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("resolved_by_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("resolution", sa.String(length=280), nullable=False, server_default=""),
            sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        )
        op.create_index("ix_content_reports_reporter_id", "content_reports", ["reporter_id"])
        op.create_index("ix_content_reports_target_type", "content_reports", ["target_type"])
        op.create_index("ix_content_reports_target_id", "content_reports", ["target_id"])
        op.create_index("ix_content_reports_status", "content_reports", ["status"])
        op.create_index("ix_content_reports_created_at", "content_reports", ["created_at"])

    if "platform_audit" not in names:
        op.create_table(
            "platform_audit",
            sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
            sa.Column("actor_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("action", sa.String(length=48), nullable=False),
            sa.Column("target_type", sa.String(length=24), nullable=False, server_default=""),
            sa.Column("target_id", sa.Integer(), nullable=True),
            sa.Column("detail", sa.String(length=500), nullable=False, server_default=""),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_platform_audit_actor_id", "platform_audit", ["actor_id"])
        op.create_index("ix_platform_audit_action", "platform_audit", ["action"])
        op.create_index("ix_platform_audit_created_at", "platform_audit", ["created_at"])


def downgrade() -> None:
    bind = op.get_bind()
    names = _tables(bind)
    for table in (
        "platform_audit",
        "content_reports",
        "app_notifications",
        "support_messages",
        "support_tickets",
        "tournament_participants",
        "tournaments",
        "reward_redemptions",
        "reward_items",
        "chat_messages",
        "conversation_participants",
        "conversations",
        "story_views",
        "stories",
    ):
        if table in names:
            op.drop_table(table)

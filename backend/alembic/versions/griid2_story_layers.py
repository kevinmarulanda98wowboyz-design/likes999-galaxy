"""Capas normalizadas, audio y reacciones de historias.

Revision ID: griid2storylayers
Revises: griid2spaceinvite

Aditivo: las historias existentes conservan sus filas y reciben una lista de
capas vacia. El audio nuevo se guarda como JSON; ``story_music`` se mantiene
para clientes antiguos. La funcion de purga y su cron solo se instalan en
PostgreSQL cuando ``pg_cron`` ya esta disponible.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "griid2storylayers"
down_revision = "griid2spaceinvite"
branch_labels = None
depends_on = None


def _columns(bind, table: str) -> set[str]:
    return {column["name"] for column in sa.inspect(bind).get_columns(table)}


def upgrade() -> None:
    bind = op.get_bind()
    tables = set(sa.inspect(bind).get_table_names())
    if "stories" in tables:
        columns = _columns(bind, "stories")
        if "poster_url" not in columns:
            op.add_column(
                "stories",
                sa.Column("poster_url", sa.String(length=255), nullable=False, server_default=""),
            )
        if "layers" not in columns:
            op.add_column(
                "stories",
                sa.Column("layers", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
            )
        if "audio" not in columns:
            op.add_column("stories", sa.Column("audio", sa.JSON(), nullable=True))
        if "visibility" not in columns:
            op.add_column(
                "stories",
                sa.Column("visibility", sa.String(length=16), nullable=False, server_default="public"),
            )
        if "views" not in columns:
            op.add_column(
                "stories",
                sa.Column("views", sa.Integer(), nullable=False, server_default="0"),
            )
    if "story_reactions" not in tables:
        op.create_table(
            "story_reactions",
            sa.Column("story_id", sa.Integer(), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("kind", sa.String(length=12), nullable=False, server_default="heart"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
            sa.ForeignKeyConstraint(["story_id"], ["stories.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
            sa.PrimaryKeyConstraint("story_id", "user_id"),
            sa.CheckConstraint(
                "kind in ('heart','fire','clap','wow')",
                name="ck_story_reactions_kind",
            ),
        )
    if bind.dialect.name == "postgresql":
        op.execute(
            """
            CREATE OR REPLACE FUNCTION purge_expired_stories() RETURNS void
            LANGUAGE sql SECURITY DEFINER AS $$
              DELETE FROM stories WHERE expires_at < now();
            $$;
            """
        )
        op.execute(
            """
            DO $$
            BEGIN
              IF EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'pg_cron') THEN
                PERFORM cron.schedule(
                  'purge-expired-stories',
                  '*/10 * * * *',
                  'SELECT purge_expired_stories()'
                );
              END IF;
            END $$;
            """
        )


def downgrade() -> None:
    bind = op.get_bind()
    tables = set(sa.inspect(bind).get_table_names())
    if bind.dialect.name == "postgresql":
        op.execute(
            """
            DO $$
            BEGIN
              IF EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'pg_cron') THEN
                PERFORM cron.unschedule('purge-expired-stories');
              END IF;
            END $$;
            """
        )
        op.execute("DROP FUNCTION IF EXISTS purge_expired_stories()")
    if "story_reactions" in tables:
        op.drop_table("story_reactions")
    if "stories" in tables:
        columns = _columns(bind, "stories")
        for name in ("views", "visibility", "audio", "layers", "poster_url"):
            if name in columns:
                op.drop_column("stories", name)

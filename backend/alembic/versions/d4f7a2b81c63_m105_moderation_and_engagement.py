"""M105 moderation and missing engagement tables

Revision ID: d4f7a2b81c63
Revises: c1a7d3e50b42
Create Date: 2026-11-03 00:00:00.000000

Cierra dos huecos a la vez:

* **El drift de M101.** ``post_saves`` y ``post_shares`` se declararon como
  modelos pero nunca se genero su revision, asi que el esquema migrado no
  coincidia con ``Base.metadata`` y ``alembic upgrade head`` producia una base a
  la que le faltaban dos tablas. Aqui se crean, con sus indices.
* **El sistema de moderacion (M105).** El permiso ``users.is_moderator``, el
  silencio (``muted_until``/``mute_reason``), el archivado de publicaciones
  (``social_posts.archived_*``) y el libro de acciones
  (``moderation_actions``).

Es idempotente frente a una base que ya los traiga de ``create_all``: se
comprueba el estado real con el inspector antes de crear nada.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd4f7a2b81c63'
down_revision: Union[str, Sequence[str], None] = 'c1a7d3e50b42'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _columns(bind, table: str) -> set[str]:
    insp = sa.inspect(bind)
    if table not in insp.get_table_names():
        return set()
    return {col["name"] for col in insp.get_columns(table)}


def upgrade() -> None:
    """Crea las tablas que faltaban y las columnas de moderacion."""
    bind = op.get_bind()
    insp = sa.inspect(bind)
    names = set(insp.get_table_names())

    # --- M101: las dos tablas que el modelo declaraba sin revision --- #
    if "post_saves" not in names:
        op.create_table(
            "post_saves",
            sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
            sa.Column("post_id", sa.Integer(), sa.ForeignKey("social_posts.id"), nullable=False),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_post_saves_post_id", "post_saves", ["post_id"])
        op.create_index("ix_post_saves_user_id", "post_saves", ["user_id"])
        op.create_index(
            "uq_post_saves_pair", "post_saves", ["post_id", "user_id"], unique=True
        )

    if "post_shares" not in names:
        op.create_table(
            "post_shares",
            sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
            sa.Column("post_id", sa.Integer(), sa.ForeignKey("social_posts.id"), nullable=False),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_post_shares_post_id", "post_shares", ["post_id"])
        op.create_index("ix_post_shares_user_id", "post_shares", ["user_id"])

    # --- M105: moderacion --- #
    user_cols = _columns(bind, "users")
    if "users" in names and "is_moderator" not in user_cols:
        # ``server_default`` para no dejar la columna nula en las filas ya
        # existentes: una cuenta existente no es moderadora.
        op.add_column(
            "users",
            sa.Column("is_moderator", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        )
        op.create_index("ix_users_is_moderator", "users", ["is_moderator"])
    if "users" in names and "muted_until" not in user_cols:
        op.add_column("users", sa.Column("muted_until", sa.DateTime(timezone=True), nullable=True))
    if "users" in names and "mute_reason" not in user_cols:
        op.add_column(
            "users",
            sa.Column("mute_reason", sa.String(length=200), nullable=False, server_default=""),
        )

    post_cols = _columns(bind, "social_posts")
    if "social_posts" in names and "archived_at" not in post_cols:
        op.add_column(
            "social_posts", sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True)
        )
    if "social_posts" in names and "archived_by_id" not in post_cols:
        # SQLite no puede anadir una clave foranea con ``ADD COLUMN``: hay que
        # reconstruir la tabla, que es lo que hace el modo batch. Sin esto el
        # esquema migrado se quedaba sin la FK y la comparacion con el modelo
        # seguia detectando drift.
        with op.batch_alter_table("social_posts") as batch_op:
            batch_op.add_column(
                sa.Column(
                    "archived_by_id",
                    sa.Integer(),
                    sa.ForeignKey("users.id", name="fk_social_posts_archived_by_id"),
                    nullable=True,
                )
            )
    if "social_posts" in names and "archived_reason" not in post_cols:
        op.add_column(
            "social_posts",
            sa.Column("archived_reason", sa.String(length=200), nullable=False, server_default=""),
        )

    if "moderation_actions" not in names:
        op.create_table(
            "moderation_actions",
            sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
            sa.Column("kind", sa.String(length=24), nullable=False),
            sa.Column("actor_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("target_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
            sa.Column("post_id", sa.Integer(), sa.ForeignKey("social_posts.id"), nullable=True),
            sa.Column("reason", sa.String(length=200), nullable=False, server_default=""),
            sa.Column("until", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_moderation_actions_kind", "moderation_actions", ["kind"])
        op.create_index("ix_moderation_actions_actor_id", "moderation_actions", ["actor_id"])
        op.create_index(
            "ix_moderation_actions_target_user_id", "moderation_actions", ["target_user_id"]
        )
        op.create_index("ix_moderation_actions_post_id", "moderation_actions", ["post_id"])
        op.create_index("ix_moderation_actions_created_at", "moderation_actions", ["created_at"])


def downgrade() -> None:
    """Retira lo que esta revision anadio, en orden inverso."""
    bind = op.get_bind()
    insp = sa.inspect(bind)
    names = set(insp.get_table_names())

    if "moderation_actions" in names:
        for idx in (
            "ix_moderation_actions_created_at",
            "ix_moderation_actions_post_id",
            "ix_moderation_actions_target_user_id",
            "ix_moderation_actions_actor_id",
            "ix_moderation_actions_kind",
        ):
            op.drop_index(idx, table_name="moderation_actions")
        op.drop_table("moderation_actions")

    post_cols = _columns(bind, "social_posts")
    if "archived_reason" in post_cols:
        op.drop_column("social_posts", "archived_reason")
    if "archived_by_id" in post_cols:
        # Mismo motivo que en ``upgrade``: la columna arrastra una FK, asi que
        # SQLite necesita reconstruir la tabla para retirarla.
        with op.batch_alter_table("social_posts") as batch_op:
            batch_op.drop_column("archived_by_id")
    if "archived_at" in post_cols:
        op.drop_column("social_posts", "archived_at")

    user_cols = _columns(bind, "users")
    if "mute_reason" in user_cols:
        op.drop_column("users", "mute_reason")
    if "muted_until" in user_cols:
        op.drop_column("users", "muted_until")
    if "is_moderator" in user_cols:
        op.drop_index("ix_users_is_moderator", table_name="users")
        op.drop_column("users", "is_moderator")

    if "post_shares" in names:
        op.drop_index("ix_post_shares_user_id", table_name="post_shares")
        op.drop_index("ix_post_shares_post_id", table_name="post_shares")
        op.drop_table("post_shares")
    if "post_saves" in names:
        op.drop_index("uq_post_saves_pair", table_name="post_saves")
        op.drop_index("ix_post_saves_user_id", table_name="post_saves")
        op.drop_index("ix_post_saves_post_id", table_name="post_saves")
        op.drop_table("post_saves")

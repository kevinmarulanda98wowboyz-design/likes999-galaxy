"""Enlaces de invitacion para grupos y clanes.

Revision ID: griid2spaceinvite
Revises: griid2userpresence

Additive only: anade ``community_spaces.invite_code`` para que un enlace
portador permita unirse sin depender de una invitacion nominal. Las filas
historicas quedan con cadena vacia y el endpoint de gestion genera el codigo
la primera vez que se solicita.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "griid2spaceinvite"
down_revision = "griid2userpresence"
branch_labels = None
depends_on = None


def _columns(bind, table: str) -> set[str]:
    return {column["name"] for column in sa.inspect(bind).get_columns(table)}


def upgrade() -> None:
    bind = op.get_bind()
    if "community_spaces" not in set(sa.inspect(bind).get_table_names()):
        return
    if "invite_code" not in _columns(bind, "community_spaces"):
        op.add_column(
            "community_spaces",
            sa.Column(
                "invite_code",
                sa.String(length=32),
                nullable=False,
                server_default="",
            ),
        )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_community_spaces_invite_code "
        "ON community_spaces (invite_code)"
    )


def downgrade() -> None:
    bind = op.get_bind()
    if "community_spaces" not in set(sa.inspect(bind).get_table_names()):
        return
    op.execute("DROP INDEX IF EXISTS ix_community_spaces_invite_code")
    if "invite_code" in _columns(bind, "community_spaces"):
        op.drop_column("community_spaces", "invite_code")

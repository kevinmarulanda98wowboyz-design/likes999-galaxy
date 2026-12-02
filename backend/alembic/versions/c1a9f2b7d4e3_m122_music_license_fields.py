"""M122: licencia y atribucion musical en publicaciones e historias.

Solo anade columnas: no borra ni reescribe filas existentes. Las columnas de
texto nacen con ``server_default`` vacio para que las filas historicas sigan
siendo validas; las de licencia quedan en ``NULL`` porque una fila antigua no
tiene ese dato y no se inventa.

Revision ID: c1a9f2b7d4e3
Revises: 27685fc0b3f1
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "c1a9f2b7d4e3"
down_revision = "27685fc0b3f1"
branch_labels = None
depends_on = None

TEXT_COLUMNS = (
    ("license_id", 32),
    ("license_name", 64),
    ("license_url", 255),
    ("terms_credit", 16),
    ("attribution", 32),
    ("credit_line", 255),
    ("source_page", 255),
    ("page_url", 255),
    ("preview_url", 500),
    ("original_url", 500),
)

BOOL_COLUMNS = ("terms_commercial", "terms_share_alike")


def _add(table: str) -> None:
    with op.batch_alter_table(table) as batch:
        for name, length in TEXT_COLUMNS:
            batch.add_column(
                sa.Column(name, sa.String(length), nullable=False, server_default="")
            )
        for name in BOOL_COLUMNS:
            batch.add_column(sa.Column(name, sa.Boolean(), nullable=True))


def upgrade() -> None:
    _add("post_music")
    _add("story_music")


def downgrade() -> None:
    for table in ("story_music", "post_music"):
        with op.batch_alter_table(table) as batch:
            for name in BOOL_COLUMNS:
                batch.drop_column(name)
            for name, _length in reversed(TEXT_COLUMNS):
                batch.drop_column(name)

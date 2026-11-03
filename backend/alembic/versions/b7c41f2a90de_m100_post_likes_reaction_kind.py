"""M100 post_likes reaction kind

Revision ID: b7c41f2a90de
Revises: 99a6bd04ecc3
Create Date: 2026-11-02 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b7c41f2a90de'
down_revision: Union[str, Sequence[str], None] = '99a6bd04ecc3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add the reaction kind to post_likes."""
    with op.batch_alter_table('post_likes', schema=None) as batch_op:
        # ``server_default``: la tabla ya tiene filas en produccion y las
        # reacciones anteriores a M100 eran todas "like". El DDL las rellena sin
        # reescribir ninguna fila a mano.
        batch_op.add_column(
            sa.Column('kind', sa.String(length=16), nullable=False, server_default='like')
        )


def downgrade() -> None:
    """Drop the reaction kind from post_likes."""
    with op.batch_alter_table('post_likes', schema=None) as batch_op:
        batch_op.drop_column('kind')

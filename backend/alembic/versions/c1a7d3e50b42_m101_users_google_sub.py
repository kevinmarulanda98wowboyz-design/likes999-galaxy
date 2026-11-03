"""M101 users.google_sub

Revision ID: c1a7d3e50b42
Revises: b7c41f2a90de
Create Date: 2026-11-05 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c1a7d3e50b42'
down_revision: Union[str, Sequence[str], None] = 'b7c41f2a90de'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add the stable Google subject id to users."""
    with op.batch_alter_table('users', schema=None) as batch_op:
        # ``server_default=''``: las cuentas anteriores a M101 no tienen Google
        # vinculado, y vacio es exactamente "solo contrasena". El DDL rellena las
        # filas existentes sin reescribirlas a mano.
        batch_op.add_column(
            sa.Column(
                'google_sub',
                sa.String(length=64),
                nullable=False,
                server_default='',
            )
        )
        batch_op.create_index('ix_users_google_sub', ['google_sub'], unique=False)


def downgrade() -> None:
    """Drop the Google subject id from users."""
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.drop_index('ix_users_google_sub')
        batch_op.drop_column('google_sub')

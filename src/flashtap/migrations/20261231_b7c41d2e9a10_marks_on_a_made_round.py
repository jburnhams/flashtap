"""marks on a made round

Revision ID: b7c41d2e9a10
Revises: 282e1517eadd
Create Date: 2026-12-31 23:50:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b7c41d2e9a10"
down_revision: str | Sequence[str] | None = "282e1517eadd"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table("made_rounds", schema=None) as batch_op:
        batch_op.add_column(sa.Column("watch", sa.Boolean(), server_default=sa.false(), nullable=False))
        batch_op.add_column(sa.Column("negative", sa.Boolean(), server_default=sa.false(), nullable=False))


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table("made_rounds", schema=None) as batch_op:
        batch_op.drop_column("negative")
        batch_op.drop_column("watch")

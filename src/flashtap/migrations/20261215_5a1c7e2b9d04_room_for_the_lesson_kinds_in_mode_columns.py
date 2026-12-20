"""room for the lesson kinds in the mode columns

Revision ID: 5a1c7e2b9d04
Revises: 2ed08e704fb7
Create Date: 2026-12-15 18:50:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "5a1c7e2b9d04"
down_revision: str | Sequence[str] | None = "2ed08e704fb7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = (("attempts", False), ("decisions", True), ("player_events", True))


def upgrade() -> None:
    """The lesson kinds (`lesson_<sort>_<skill id>`) are longer than 32 characters."""
    for table, nullable in TABLES:
        with op.batch_alter_table(table, schema=None) as batch_op:
            batch_op.alter_column(
                "mode", existing_type=sa.String(length=32), type_=sa.String(length=120), existing_nullable=nullable
            )


def downgrade() -> None:
    """Downgrade schema."""
    for table, nullable in TABLES:
        with op.batch_alter_table(table, schema=None) as batch_op:
            batch_op.alter_column(
                "mode", existing_type=sa.String(length=120), type_=sa.String(length=32), existing_nullable=nullable
            )

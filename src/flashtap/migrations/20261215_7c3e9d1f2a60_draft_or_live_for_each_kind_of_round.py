"""draft or live for each kind of round

Revision ID: 7c3e9d1f2a60
Revises: 5a1c7e2b9d04
Create Date: 2026-12-15 19:50:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "7c3e9d1f2a60"
down_revision: str | Sequence[str] | None = "5a1c7e2b9d04"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """The table, and the first decision: a kind with five right answers is live (not a story or lesson kind, which
    the owner paused), so an install that has been played keeps what its learners already use. An install with no
    answers gets no rows: nothing is decided, and every kind is live."""
    op.create_table(
        "round_status",
        sa.Column("mode", sa.String(length=120), nullable=False),
        sa.Column("status", sa.String(length=8), nullable=False),
        sa.Column("note", sa.String(length=200), server_default="", nullable=False),
        sa.Column("changed_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("mode", name=op.f("pk_round_status")),
    )
    op.execute(
        "INSERT INTO round_status (mode, status, note, changed_at) "
        "SELECT mode, 'live', 'seeded: 5 or more right answers', CURRENT_TIMESTAMP FROM attempts "
        "WHERE outcome = 'right' AND mode NOT LIKE 'story%' AND mode NOT LIKE 'lesson%' "
        "GROUP BY mode HAVING COUNT(*) >= 5"
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("round_status")

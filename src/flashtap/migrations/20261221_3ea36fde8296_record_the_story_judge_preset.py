"""Record the story judge preset; main's template migration now owns the column.

Revision ID: 3ea36fde8296
Revises: 817540da053d
Create Date: 2026-12-21 08:34:54.791901

"""

from collections.abc import Sequence

# The original pilot revision preceded main's template migration. Keep its id as a no-op descendant rather than
# adding or dropping `judge_preset` twice: 149662db0048 already owns that entire shared-model advance.
revision: str = "3ea36fde8296"
down_revision: str | Sequence[str] | None = "817540da053d"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """The required nullable `story_scores.judge_preset` column exists from 149662db0048."""


def downgrade() -> None:
    """Leave `judge_preset` for 149662db0048's downgrade, which owns the column."""

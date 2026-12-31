"""per-source auto-apply pause

Revision ID: 0009_outcomes
Revises: 0008_billing
Create Date: 2026-12-31
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0009_outcomes"
down_revision: Union[str, None] = "0008_billing"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("job_preferences", sa.Column("paused_sources", sa.JSON(), nullable=False, server_default="[]"))


def downgrade() -> None:
    op.drop_column("job_preferences", "paused_sources")

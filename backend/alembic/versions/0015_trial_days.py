"""remember the trial length an admin saved

Revision ID: 0015_trial_days
Revises: 0014_ats_resolution
Create Date: 2027-01-01
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0015_trial_days"
down_revision: Union[str, None] = "0014_ats_resolution"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("trial_days", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "trial_days")

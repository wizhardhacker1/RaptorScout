"""selected career profiles

Revision ID: 0019_career_profiles
Revises: 0018_suggested_skills
Create Date: 2027-01-01
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0019_career_profiles"
down_revision: Union[str, None] = "0018_suggested_skills"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("job_preferences", sa.Column("career_profiles", sa.JSON(), nullable=False, server_default="[]"))


def downgrade() -> None:
    op.drop_column("job_preferences", "career_profiles")

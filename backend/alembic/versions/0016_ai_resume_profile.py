"""projects, AI parse note, and behavioral profile

Revision ID: 0016_ai_resume_profile
Revises: 0015_trial_days
Create Date: 2027-01-01
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0016_ai_resume_profile"
down_revision: Union[str, None] = "0015_trial_days"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("resumes", sa.Column("projects", sa.JSON(), nullable=False, server_default="[]"))
    op.add_column("resumes", sa.Column("ai_note", sa.String(300), nullable=False, server_default=""))
    op.add_column("resumes", sa.Column("behavioral_profile", sa.JSON(), nullable=False, server_default="{}"))


def downgrade() -> None:
    op.drop_column("resumes", "behavioral_profile")
    op.drop_column("resumes", "ai_note")
    op.drop_column("resumes", "projects")

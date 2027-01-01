"""store uploaded resume text and parsed profile

Revision ID: 0010_uploaded_resume
Revises: 0009_outcomes
Create Date: 2027-01-01
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0010_uploaded_resume"
down_revision: Union[str, None] = "0009_outcomes"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("resumes", sa.Column("uploaded_text", sa.Text(), nullable=False, server_default=""))
    op.add_column("resumes", sa.Column("uploaded_profile", sa.JSON(), nullable=False, server_default="{}"))


def downgrade() -> None:
    op.drop_column("resumes", "uploaded_profile")
    op.drop_column("resumes", "uploaded_text")

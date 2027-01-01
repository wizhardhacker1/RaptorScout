"""suggested skills inferred from resume evidence

Revision ID: 0018_suggested_skills
Revises: 0017_auth_sessions
Create Date: 2027-01-01
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0018_suggested_skills"
down_revision: Union[str, None] = "0017_auth_sessions"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("resumes", sa.Column("suggested_skills", sa.JSON(), nullable=False, server_default="[]"))


def downgrade() -> None:
    op.drop_column("resumes", "suggested_skills")

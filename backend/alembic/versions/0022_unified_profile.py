"""unified profile provenance and target roles

Revision ID: 0022_unified_profile
Revises: 0021_candidate_graph
Create Date: 2027-01-01
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0022_unified_profile"
down_revision: Union[str, None] = "0021_candidate_graph"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("resumes", sa.Column("field_provenance", sa.JSON(), nullable=False, server_default="{}"))
    op.add_column("resumes", sa.Column("profile_suggestions", sa.JSON(), nullable=False, server_default="{}"))
    op.add_column("job_preferences", sa.Column("target_roles", sa.JSON(), nullable=False, server_default="[]"))
    op.add_column("job_preferences", sa.Column("field_provenance", sa.JSON(), nullable=False, server_default="{}"))


def downgrade() -> None:
    op.drop_column("job_preferences", "field_provenance")
    op.drop_column("job_preferences", "target_roles")
    op.drop_column("resumes", "profile_suggestions")
    op.drop_column("resumes", "field_provenance")

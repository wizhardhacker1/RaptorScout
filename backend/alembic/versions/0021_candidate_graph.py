"""unified candidate graph and parser version

Revision ID: 0021_candidate_graph
Revises: 0020_location_prefs
Create Date: 2027-01-01
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0021_candidate_graph"
down_revision: Union[str, None] = "0020_location_prefs"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("resumes", sa.Column("candidate_graph", sa.JSON(), nullable=False, server_default="{}"))
    op.add_column("resumes", sa.Column("parser_version", sa.Integer(), nullable=False, server_default="0"))


def downgrade() -> None:
    op.drop_column("resumes", "parser_version")
    op.drop_column("resumes", "candidate_graph")

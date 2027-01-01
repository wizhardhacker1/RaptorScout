"""certifications, pending upload, and agent claims

Revision ID: 0012_builder_agent
Revises: 0011_board_controls
Create Date: 2027-01-01
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0012_builder_agent"
down_revision: Union[str, None] = "0011_board_controls"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("resumes", sa.Column("certifications", sa.JSON(), nullable=False, server_default="[]"))
    op.add_column("resumes", sa.Column("pending_upload", sa.JSON(), nullable=False, server_default="{}"))
    op.add_column("applications", sa.Column("agent_claim_id", sa.String(36), nullable=False, server_default=""))
    op.add_column("applications", sa.Column("agent_claimed_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("applications", "agent_claimed_at")
    op.drop_column("applications", "agent_claim_id")
    op.drop_column("resumes", "pending_upload")
    op.drop_column("resumes", "certifications")

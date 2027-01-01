"""store resolved ATS apply URL and login-only aggregator jobs

Revision ID: 0014_ats_resolution
Revises: 0013_admin_agents
Create Date: 2027-01-01
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0014_ats_resolution"
down_revision: Union[str, None] = "0013_admin_agents"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("jobs", sa.Column("resolved_apply_url", sa.String(1000), nullable=False, server_default=""))
    op.add_column("jobs", sa.Column("ats_type", sa.String(40), nullable=False, server_default=""))
    op.add_column("jobs", sa.Column("needs_login", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("jobs", sa.Column("guest_apply", sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade() -> None:
    op.drop_column("jobs", "guest_apply")
    op.drop_column("jobs", "needs_login")
    op.drop_column("jobs", "ats_type")
    op.drop_column("jobs", "resolved_apply_url")

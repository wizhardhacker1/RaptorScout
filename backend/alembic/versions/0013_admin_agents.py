"""admin-managed agents and revoke user-created tokens

Revision ID: 0013_admin_agents
Revises: 0012_builder_agent
Create Date: 2027-01-01
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0013_admin_agents"
down_revision: Union[str, None] = "0012_builder_agent"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("agent_tokens", sa.Column("paused_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("agent_tokens", sa.Column("allowed_user_ids", sa.JSON(), nullable=False, server_default="[]"))
    op.add_column("agent_tokens", sa.Column("allowed_boards", sa.JSON(), nullable=False, server_default="[]"))
    op.add_column("applications", sa.Column("applied_by_agent", sa.String(120), nullable=False, server_default=""))
    op.execute("UPDATE agent_tokens SET revoked_at = CURRENT_TIMESTAMP WHERE revoked_at IS NULL")


def downgrade() -> None:
    op.drop_column("applications", "applied_by_agent")
    op.drop_column("agent_tokens", "allowed_boards")
    op.drop_column("agent_tokens", "allowed_user_ids")
    op.drop_column("agent_tokens", "paused_at")

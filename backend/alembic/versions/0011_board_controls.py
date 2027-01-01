"""board policies, opt-out lists, vault rotation age, health counters

Revision ID: 0011_board_controls
Revises: 0010_uploaded_resume
Create Date: 2027-01-01
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0011_board_controls"
down_revision: Union[str, None] = "0010_uploaded_resume"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("vault_rotate_days", sa.Integer(), nullable=False, server_default="90"))
    op.add_column("job_preferences", sa.Column("board_opt_out", sa.JSON(), nullable=False, server_default="[]"))
    op.add_column("source_health", sa.Column("consecutive_failures", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("source_health", sa.Column("login_ok", sa.Boolean(), nullable=False, server_default=sa.true()))
    op.add_column("source_health", sa.Column("selector_ok", sa.Boolean(), nullable=False, server_default=sa.true()))
    op.create_table(
        "board_policies",
        sa.Column("source", sa.String(40), primary_key=True),
        sa.Column("disabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("max_per_hour", sa.Integer(), nullable=False, server_default="6"),
        sa.Column("max_per_day", sa.Integer(), nullable=False, server_default="20"),
        sa.Column("respect_robots", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("respect_terms", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("board_policies")
    op.drop_column("source_health", "selector_ok")
    op.drop_column("source_health", "login_ok")
    op.drop_column("source_health", "consecutive_failures")
    op.drop_column("job_preferences", "board_opt_out")
    op.drop_column("users", "vault_rotate_days")

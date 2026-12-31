"""alerts, resume versions, audit hash chain, onboarding prefs

Revision ID: 0004_alerts_versions_audit
Revises: 0003_integrations_review
Create Date: 2026-12-31
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0004_alerts_versions_audit"
down_revision: Union[str, None] = "0003_integrations_review"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("notify_prefs", sa.JSON(), nullable=False, server_default=sa.text("'{}'")))
    op.add_column("users", sa.Column("quiet_hours_start", sa.String(5), nullable=False, server_default=""))
    op.add_column("users", sa.Column("quiet_hours_end", sa.String(5), nullable=False, server_default=""))
    op.add_column("users", sa.Column("alert_batch_minutes", sa.Integer(), nullable=False, server_default="15"))
    op.add_column("users", sa.Column("audit_retention_days", sa.Integer(), nullable=False, server_default="365"))
    op.add_column("resumes", sa.Column("current_version_id", sa.String(36), nullable=False, server_default=""))
    op.add_column("job_preferences", sa.Column("min_pay", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("job_preferences", sa.Column("pay_period", sa.String(20), nullable=False, server_default="salary"))
    op.add_column("job_preferences", sa.Column("schedule", sa.String(80), nullable=False, server_default=""))
    op.add_column("job_preferences", sa.Column("job_types", sa.JSON(), nullable=False, server_default=sa.text("'[]'")))
    op.add_column("job_preferences", sa.Column("radius_miles", sa.Integer(), nullable=False, server_default="25"))
    op.add_column("applications", sa.Column("master_version_id", sa.String(36), nullable=False, server_default=""))
    op.create_index("ix_applications_master_version_id", "applications", ["master_version_id"])
    op.add_column("audit_logs", sa.Column("prev_hash", sa.String(64), nullable=False, server_default=""))
    op.add_column("audit_logs", sa.Column("row_hash", sa.String(64), nullable=False, server_default=""))
    op.add_column("audit_logs", sa.Column("purpose", sa.String(80), nullable=False, server_default=""))
    op.add_column("audit_logs", sa.Column("application_id", sa.String(36), nullable=False, server_default=""))
    op.add_column("audit_logs", sa.Column("credential_id", sa.String(36), nullable=False, server_default=""))
    op.add_column("audit_logs", sa.Column("actor", sa.String(80), nullable=False, server_default=""))
    op.create_index("ix_audit_logs_row_hash", "audit_logs", ["row_hash"])

    op.create_table(
        "resume_versions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("snapshot", sa.JSON(), nullable=False),
        sa.Column("change_note", sa.String(300), nullable=False, server_default=""),
        sa.Column("archived", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "version_number", name="uq_user_resume_version"),
    )
    op.create_index("ix_resume_versions_user_id", "resume_versions", ["user_id"])

    op.create_table(
        "alert_queue",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("event", sa.String(40), nullable=False),
        sa.Column("title", sa.String(200), nullable=False, server_default=""),
        sa.Column("body", sa.Text(), nullable=False, server_default=""),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("flushed", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_alert_queue_user_id", "alert_queue", ["user_id"])


def downgrade() -> None:
    op.drop_table("alert_queue")
    op.drop_table("resume_versions")

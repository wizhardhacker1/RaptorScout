"""integrations, review, watchlist, agent tokens, source health

Revision ID: 0003_integrations_review
Revises: 0002_user_role
Create Date: 2026-12-31
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0003_integrations_review"
down_revision: Union[str, None] = "0002_user_role"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("review_mode", sa.String(20), nullable=False, server_default="auto"))
    op.add_column("users", sa.Column("auto_submit_threshold", sa.Integer(), nullable=False, server_default="85"))
    op.add_column("users", sa.Column("review_floor", sa.Integer(), nullable=False, server_default="70"))
    op.add_column("users", sa.Column("interview_state", sa.JSON(), nullable=False, server_default=sa.text("'{}'")))
    op.add_column("users", sa.Column("under_18", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("jobs", sa.Column("canonical_key", sa.String(500), nullable=False, server_default=""))
    op.add_column("jobs", sa.Column("attribution", sa.String(300), nullable=False, server_default=""))
    op.create_index("ix_jobs_canonical_key", "jobs", ["canonical_key"])
    op.add_column("applications", sa.Column("match_breakdown", sa.JSON(), nullable=False, server_default=sa.text("'{}'")))
    op.add_column("applications", sa.Column("cover_letter", sa.Text(), nullable=False, server_default=""))
    op.add_column("applications", sa.Column("qa_answers", sa.JSON(), nullable=False, server_default=sa.text("'[]'")))
    op.add_column("applications", sa.Column("pdf_sha256", sa.String(64), nullable=False, server_default=""))
    op.add_column("applications", sa.Column("approved_pdf_sha256", sa.String(64), nullable=False, server_default=""))
    op.add_column("applications", sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("applications", sa.Column("skip_reason", sa.String(300), nullable=False, server_default=""))
    op.add_column("inbox_messages", sa.Column("dkim_pass", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("inbox_messages", sa.Column("spf_pass", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("inbox_messages", sa.Column("auth_verified", sa.Boolean(), nullable=False, server_default=sa.false()))

    op.create_table(
        "user_integrations",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("provider", sa.String(40), nullable=False),
        sa.Column("config_encrypted", sa.Text(), nullable=False, server_default=""),
        sa.Column("public_meta", sa.JSON(), nullable=False),
        sa.Column("last4", sa.String(8), nullable=False, server_default=""),
        sa.Column("key_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("status", sa.String(40), nullable=False, server_default="connected"),
        sa.Column("last_success_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_test_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.String(300), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("rotated_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("user_id", "provider", name="uq_user_provider"),
    )
    op.create_index("ix_user_integrations_user_id", "user_integrations", ["user_id"])

    op.create_table(
        "watchlist_entries",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source", sa.String(40), nullable=False),
        sa.Column("slug", sa.String(120), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "source", "slug", name="uq_watch_slug"),
    )
    op.create_index("ix_watchlist_entries_user_id", "watchlist_entries", ["user_id"])

    op.create_table(
        "agent_tokens",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(120), nullable=False, server_default="agent"),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("secret_encrypted", sa.Text(), nullable=False),
        sa.Column("scopes", sa.JSON(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_agent_tokens_user_id", "agent_tokens", ["user_id"])
    op.create_index("ix_agent_tokens_token_hash", "agent_tokens", ["token_hash"])

    op.create_table(
        "agent_replays",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("token_id", sa.String(36), sa.ForeignKey("agent_tokens.id", ondelete="CASCADE"), nullable=False),
        sa.Column("signature", sa.String(80), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("token_id", "signature", name="uq_agent_replay"),
    )

    op.create_table(
        "source_health",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), nullable=True),
        sa.Column("source", sa.String(40), nullable=False),
        sa.Column("mode", sa.String(20), nullable=False, server_default="live"),
        sa.Column("last_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("success_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("jobs_24h", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("jobs_7d", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("rate_limited", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("last_error", sa.String(300), nullable=False, server_default=""),
        sa.Column("key_configured", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.UniqueConstraint("user_id", "source", name="uq_user_source_health"),
    )

    op.create_table(
        "bookmark_saves",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("url", sa.String(1000), nullable=False),
        sa.Column("title", sa.String(300), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("bookmark_saves")
    op.drop_table("source_health")
    op.drop_table("agent_replays")
    op.drop_table("agent_tokens")
    op.drop_table("watchlist_entries")
    op.drop_table("user_integrations")

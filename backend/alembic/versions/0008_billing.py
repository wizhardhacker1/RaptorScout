"""pay-after-hire billing settings and invoices

Revision ID: 0008_billing
Revises: 0007_accounts_staff
Create Date: 2026-12-31
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0008_billing"
down_revision: Union[str, None] = "0007_accounts_staff"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("billing_terms_version", sa.Integer(), nullable=True))
    op.add_column("users", sa.Column("billing_terms_accepted_at", sa.DateTime(timezone=True), nullable=True))
    op.create_table(
        "billing_settings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("fee_type", sa.String(20), nullable=False, server_default=""),
        sa.Column("fee_flat_cents", sa.Integer(), nullable=True),
        sa.Column("fee_percent", sa.Integer(), nullable=True),
        sa.Column("grace_days", sa.Integer(), nullable=False, server_default="30"),
        sa.Column("installment_count", sa.Integer(), nullable=True),
        sa.Column("venmo_handle", sa.String(40), nullable=False, server_default=""),
        sa.Column("zelle_destination", sa.String(320), nullable=False, server_default=""),
        sa.Column("terms_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "invoices",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("application_id", sa.String(36), sa.ForeignKey("applications.id", ondelete="CASCADE"), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="outstanding"),
        sa.Column("fee_type", sa.String(20), nullable=False, server_default=""),
        sa.Column("fee_percent", sa.Integer(), nullable=True),
        sa.Column("first_month_salary_cents", sa.Integer(), nullable=True),
        sa.Column("amount_cents", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("discount_cents", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("installment_count", sa.Integer(), nullable=True),
        sa.Column("terms_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("payment_reference", sa.String(120), nullable=False, server_default=""),
        sa.Column("payment_claimed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("staff_note", sa.String(300), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_invoices_user_id", "invoices", ["user_id"])
    op.create_index("ix_invoices_application_id", "invoices", ["application_id"])
    op.create_index("ix_invoices_status", "invoices", ["status"])
    op.create_unique_constraint("uq_invoice_application", "invoices", ["application_id"])


def downgrade() -> None:
    op.drop_constraint("uq_invoice_application", "invoices", type_="unique")
    op.drop_index("ix_invoices_status", table_name="invoices")
    op.drop_index("ix_invoices_application_id", table_name="invoices")
    op.drop_index("ix_invoices_user_id", table_name="invoices")
    op.drop_table("invoices")
    op.drop_table("billing_settings")
    op.drop_column("users", "billing_terms_accepted_at")
    op.drop_column("users", "billing_terms_version")

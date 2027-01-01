"""normalized location and work setting preferences

Revision ID: 0020_location_prefs
Revises: 0019_career_profiles
Create Date: 2027-01-01
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0020_location_prefs"
down_revision: Union[str, None] = "0019_career_profiles"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("job_preferences", sa.Column("location_label", sa.String(200), nullable=False, server_default=""))
    op.add_column("job_preferences", sa.Column("location_city", sa.String(120), nullable=False, server_default=""))
    op.add_column("job_preferences", sa.Column("location_state", sa.String(40), nullable=False, server_default=""))
    op.add_column("job_preferences", sa.Column("location_zip", sa.String(20), nullable=False, server_default=""))
    op.add_column("job_preferences", sa.Column("location_lat", sa.Float(), nullable=True))
    op.add_column("job_preferences", sa.Column("location_lon", sa.Float(), nullable=True))
    op.add_column("job_preferences", sa.Column("work_settings", sa.JSON(), nullable=False, server_default="[]"))
    op.add_column("job_preferences", sa.Column("willing_to_relocate", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("job_preferences", sa.Column("relocate_to", sa.String(200), nullable=False, server_default=""))
    op.add_column("job_preferences", sa.Column("timezone", sa.String(80), nullable=False, server_default=""))


def downgrade() -> None:
    for name in (
        "timezone",
        "relocate_to",
        "willing_to_relocate",
        "work_settings",
        "location_lon",
        "location_lat",
        "location_zip",
        "location_state",
        "location_city",
        "location_label",
    ):
        op.drop_column("job_preferences", name)

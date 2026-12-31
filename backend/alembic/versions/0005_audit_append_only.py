"""append-only audit log trigger and maintenance prune function

Revision ID: 0005_audit_append_only
Revises: 0004_alerts_versions_audit
Create Date: 2026-12-31
"""

from typing import Sequence, Union

from alembic import op

revision: str = "0005_audit_append_only"
down_revision: Union[str, None] = "0004_alerts_versions_audit"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
          IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'raptorscout_maint') THEN
            CREATE ROLE raptorscout_maint NOLOGIN;
          END IF;
        END
        $$;
        """
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION audit_logs_append_only()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
          RAISE EXCEPTION 'audit_logs is append-only';
        END;
        $$;
        """
    )
    op.execute("DROP TRIGGER IF EXISTS audit_logs_no_update ON audit_logs")
    op.execute("DROP TRIGGER IF EXISTS audit_logs_no_delete ON audit_logs")
    op.execute("DROP TRIGGER IF EXISTS audit_logs_no_truncate ON audit_logs")
    op.execute(
        """
        CREATE TRIGGER audit_logs_no_update
        BEFORE UPDATE ON audit_logs
        FOR EACH ROW EXECUTE FUNCTION audit_logs_append_only()
        """
    )
    op.execute(
        """
        CREATE TRIGGER audit_logs_no_delete
        BEFORE DELETE ON audit_logs
        FOR EACH ROW EXECUTE FUNCTION audit_logs_append_only()
        """
    )
    op.execute(
        """
        CREATE TRIGGER audit_logs_no_truncate
        BEFORE TRUNCATE ON audit_logs
        FOR EACH STATEMENT EXECUTE FUNCTION audit_logs_append_only()
        """
    )
    op.execute("REVOKE UPDATE, DELETE, TRUNCATE ON audit_logs FROM PUBLIC")
    op.execute(
        """
        CREATE OR REPLACE FUNCTION prune_audit_logs(retention_days integer)
        RETURNS integer
        LANGUAGE plpgsql
        SECURITY DEFINER
        SET search_path = public
        AS $$
        DECLARE
          removed integer;
        BEGIN
          IF retention_days < 30 THEN
            RAISE EXCEPTION 'retention_days must be at least 30';
          END IF;
          ALTER TABLE audit_logs DISABLE TRIGGER audit_logs_no_delete;
          DELETE FROM audit_logs
          WHERE created_at < (NOW() AT TIME ZONE 'utc') - make_interval(days => retention_days);
          GET DIAGNOSTICS removed = ROW_COUNT;
          ALTER TABLE audit_logs ENABLE TRIGGER audit_logs_no_delete;
          RETURN removed;
        END;
        $$;
        """
    )
    op.execute("REVOKE ALL ON FUNCTION prune_audit_logs(integer) FROM PUBLIC")
    op.execute("GRANT EXECUTE ON FUNCTION prune_audit_logs(integer) TO raptorscout_maint")
    op.execute("GRANT SELECT, DELETE ON audit_logs TO raptorscout_maint")


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS prune_audit_logs(integer)")
    op.execute("DROP TRIGGER IF EXISTS audit_logs_no_truncate ON audit_logs")
    op.execute("DROP TRIGGER IF EXISTS audit_logs_no_delete ON audit_logs")
    op.execute("DROP TRIGGER IF EXISTS audit_logs_no_update ON audit_logs")
    op.execute("DROP FUNCTION IF EXISTS audit_logs_append_only()")

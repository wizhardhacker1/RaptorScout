import os
import subprocess
import sys
import uuid
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text

PG_URL = os.getenv("AUDIT_TEST_DATABASE_URL", "")


@pytest.mark.skipif(not PG_URL, reason="AUDIT_TEST_DATABASE_URL is not set")
def test_audit_update_and_delete_fail_on_postgres():
    env = os.environ.copy()
    env["DATABASE_URL"] = PG_URL
    env["JWT_SECRET"] = env.get("JWT_SECRET") or "test-jwt-secret-value-32chars-ok"
    env["ENCRYPTION_KEY_V1"] = env.get("ENCRYPTION_KEY_V1") or "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=Path(__file__).resolve().parents[1],
        env=env,
        check=True,
    )
    engine = create_engine(PG_URL)
    row_id = str(uuid.uuid4())
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO audit_logs (id, user_id, action, detail, ip, prev_hash, row_hash, purpose, application_id, credential_id, actor, created_at)
                VALUES (:id, NULL, 'login', 'ok', '', '', 'abc', '', '', '', '', NOW())
                """
            ),
            {"id": row_id},
        )
    with engine.connect() as conn:
        with pytest.raises(Exception, match="append-only"):
            conn.execute(text("UPDATE audit_logs SET detail = 'tampered' WHERE id = :id"), {"id": row_id})
            conn.commit()
    with engine.connect() as conn:
        with pytest.raises(Exception, match="append-only"):
            conn.execute(text("DELETE FROM audit_logs WHERE id = :id"), {"id": row_id})
            conn.commit()
    with engine.connect() as conn:
        count = conn.execute(text("SELECT count(*) FROM audit_logs WHERE id = :id"), {"id": row_id}).scalar()
        assert count == 1

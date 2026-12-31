import base64
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# Configure environment before app import.
TEST_KEY = base64.b64encode(b"0" * 32).decode()
os.environ["ENVIRONMENT"] = "test"
os.environ["JWT_SECRET"] = "test-jwt-secret-value-32chars-ok"
os.environ["ENCRYPTION_KEY_V1"] = TEST_KEY
os.environ["ENCRYPTION_KEY_VERSION"] = "1"
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["COOKIE_SECURE"] = "false"
os.environ["LLM_FORCE_MOCK"] = "1"
os.environ["LLM_PROVIDER"] = "mock"
os.environ["ENABLE_FIXTURE_SOURCE"] = "true"
os.environ["FIXTURE_JOBS_PATH"] = str(Path(__file__).resolve().parents[2] / "fixtures" / "jobs.json")
os.environ["INBOX_WEBHOOK_SECRET"] = "test-inbox-secret"
os.environ["USE_LOCAL_OBJECT_STORE"] = "1"
os.environ["LOCAL_OBJECT_ROOT"] = str(Path(__file__).resolve().parent / ".object-store")
os.environ["REDIS_URL"] = "redis://localhost:6379/0"
os.environ["CELERY_BROKER_URL"] = "memory://"
os.environ["CELERY_RESULT_BACKEND"] = "cache+memory://"

from app.config import get_settings  # noqa: E402
from app.db import Base, engine  # noqa: E402
from app.main import app  # noqa: E402

get_settings.cache_clear()


@pytest.fixture(autouse=True)
def _reset_db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture
def client():
    with TestClient(app) as c:
        csrf = c.get("/api/auth/csrf").json()["csrf_token"]
        c.headers.update({"X-CSRF-Token": csrf})
        yield c


def refresh_csrf(client: TestClient) -> None:
    token = client.cookies.get("rs_csrf") or client.get("/api/auth/csrf").json()["csrf_token"]
    client.headers.update({"X-CSRF-Token": token})

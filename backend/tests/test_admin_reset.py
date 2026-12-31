from app.cli import reset_admin
from app.db import SessionLocal
from app.models import User
from app.security import hash_password
from tests.conftest import refresh_csrf


def test_reset_admin_forces_password_change(client, capsys):
    db = SessionLocal()
    try:
        user = User(
            email="admin@example.com",
            password_hash=hash_password("CorrectHorseBattery1"),
            full_name="Admin",
            role="admin",
            mfa_enabled=True,
            mfa_secret_encrypted="not-a-real-secret",
        )
        db.add(user)
        db.commit()
    finally:
        db.close()

    assert reset_admin("admin@example.com") == 0
    printed = capsys.readouterr().out
    assert "Temporary password:" in printed
    temp = printed.split("Temporary password:", 1)[1].splitlines()[0].strip()

    login = client.post("/api/auth/login", json={"email": "admin@example.com", "password": temp})
    assert login.status_code == 200, login.text
    assert login.json()["next"] == "/change-password"
    refresh_csrf(client)
    changed = client.post(
        "/api/auth/password",
        json={"current_password": temp, "new_password": "CorrectHorseBattery2"},
    )
    assert changed.status_code == 200, changed.text
    assert changed.json()["next"] == "/mfa/setup"


def test_admin_ai_banner_when_unconfigured(client):
    client.post(
        "/api/auth/register",
        json={"email": "boss@example.com", "password": "CorrectHorseBattery1", "full_name": "Boss"},
    )
    refresh_csrf(client)
    # Non-admin cannot read the banner endpoint.
    denied = client.get("/api/admin/ai-status")
    assert denied.status_code in {401, 403}

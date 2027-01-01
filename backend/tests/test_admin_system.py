import pyotp

from tests.conftest import refresh_csrf

PASSWORD = "CorrectHorseBattery1"


def test_system_requires_admin_mfa(client, monkeypatch):
    monkeypatch.setenv("ADMIN_EMAILS", "admin@example.com")
    from app.config import get_settings

    get_settings.cache_clear()

    client.post("/api/auth/register", json={"email": "user@example.com", "password": PASSWORD, "full_name": "User"})
    refresh_csrf(client)
    denied = client.get("/api/admin/system")
    assert denied.status_code == 403

    client.post("/api/auth/logout")
    refresh_csrf(client)
    client.post("/api/auth/register", json={"email": "admin@example.com", "password": PASSWORD, "full_name": "Admin"})
    refresh_csrf(client)
    no_mfa = client.get("/api/admin/system")
    assert no_mfa.status_code == 403

    secret = client.post("/api/auth/mfa/setup").json()["secret"]
    refresh_csrf(client)
    client.post("/api/auth/mfa/verify-setup", json={"code": pyotp.TOTP(secret).now()})
    refresh_csrf(client)
    ok = client.get("/api/admin/system")
    assert ok.status_code == 200, ok.text
    body = ok.json()
    assert "version" in body
    assert "commit" in body
    assert "update_command" in body
    assert "docker.sock" not in body["update_command"]
    ai = client.get("/api/admin/ai-status")
    assert ai.status_code == 200, ai.text
    assert ai.json()["banner"].startswith("Mock AI")
    assert ai.json()["mode"] == "mock"
    get_settings.cache_clear()

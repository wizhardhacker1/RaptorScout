from datetime import timedelta

import pyotp

from tests.conftest import refresh_csrf

PASSWORD = "CorrectHorseBattery1"


def _login(client, email: str):
    client.post("/api/auth/register", json={"email": email, "password": PASSWORD, "full_name": "Session User"})
    refresh_csrf(client)
    secret = client.post("/api/auth/mfa/setup").json()["secret"]
    refresh_csrf(client)
    client.post("/api/auth/mfa/verify-setup", json={"code": pyotp.TOTP(secret).now()})
    refresh_csrf(client)


def test_activity_past_old_ttl_stays_signed_in(client, monkeypatch):
    _login(client, "session@example.com")
    assert client.get("/api/auth/me").status_code == 200
    client.cookies.delete("rs_session")
    stayed = client.get("/api/auth/me")
    assert stayed.status_code == 200, stayed.text
    assert stayed.json()["user"]["email"] == "session@example.com"
    again = client.get("/api/auth/me")
    assert again.status_code == 200


def test_refresh_reuse_after_grace_revokes_session(client, monkeypatch):
    _login(client, "reuse@example.com")
    old = client.cookies.get("rs_refresh")
    assert old
    refreshed = client.post("/api/auth/refresh")
    assert refreshed.status_code == 200, refreshed.text
    from app.services import sessions

    real = sessions.utcnow
    monkeypatch.setattr(sessions, "utcnow", lambda: real() + timedelta(seconds=30))
    client.cookies.set("rs_refresh", old)
    reused = client.post("/api/auth/refresh")
    assert reused.status_code == 401

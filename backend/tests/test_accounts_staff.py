import base64
import io
from pathlib import Path

import pyotp

from app.db import SessionLocal
from app.models import User
from tests.conftest import refresh_csrf

PASSWORD = "CorrectHorseBattery1"


def _register_mfa(client, email: str):
    client.post("/api/auth/register", json={"email": email, "password": PASSWORD, "full_name": "Pat"})
    refresh_csrf(client)
    secret = client.post("/api/auth/mfa/setup").json()["secret"]
    refresh_csrf(client)
    codes = client.post("/api/auth/mfa/verify-setup", json={"code": pyotp.TOTP(secret).now()}).json()["recovery_codes"]
    refresh_csrf(client)
    return secret, codes


def test_password_reset_hides_unknown_accounts_and_requires_mfa(client, monkeypatch):
    secret, _codes = _register_mfa(client, "reset@example.com")
    client.post("/api/auth/logout")
    refresh_csrf(client)

    sent = {}

    def fake_send(to_addr, subject, body):
        sent["body"] = body
        return True

    monkeypatch.setattr("app.routers.auth.send_email", fake_send)
    monkeypatch.setattr("app.routers.auth.get_settings", lambda: type("S", (), {"smtp_host": "smtp", "public_url": "https://localhost"})())

    missing = client.post("/api/auth/password-reset", json={"email": "nobody@example.com"})
    known = client.post("/api/auth/password-reset", json={"email": "reset@example.com"})
    assert missing.status_code == 200
    assert known.status_code == 200
    assert missing.json()["message"] == known.json()["message"]
    token = sent["body"].rsplit("token=", 1)[1].strip()

    bad = client.post(
        "/api/auth/password-reset/confirm",
        json={"token": token, "new_password": "CorrectHorseBattery2", "code": "000000"},
    )
    assert bad.status_code == 401
    refresh_csrf(client)
    ok = client.post(
        "/api/auth/password-reset/confirm",
        json={"token": token, "new_password": "CorrectHorseBattery2", "code": pyotp.TOTP(secret).now()},
    )
    assert ok.status_code == 200, ok.text
    refresh_csrf(client)
    again = client.post(
        "/api/auth/password-reset/confirm",
        json={"token": token, "new_password": "CorrectHorseBattery3", "code": pyotp.TOTP(secret).now()},
    )
    assert again.status_code == 400


def test_support_cannot_change_roles_and_user_cannot_list(client, monkeypatch):
    monkeypatch.setenv("ADMIN_EMAILS", "admin@example.com")
    from app.config import get_settings

    get_settings.cache_clear()
    _register_mfa(client, "member@example.com")
    denied = client.get("/api/admin/users")
    assert denied.status_code == 403

    client.post("/api/auth/logout")
    refresh_csrf(client)
    _register_mfa(client, "admin@example.com")
    created = client.get("/api/admin/users?q=member")
    assert created.status_code == 200, created.text
    member_id = created.json()["users"][0]["id"]
    role = client.post(f"/api/admin/users/{member_id}/role", json={"role": "support"})
    assert role.status_code == 200, role.text

    client.post("/api/auth/logout")
    refresh_csrf(client)
    client.post("/api/auth/login", json={"email": "member@example.com", "password": PASSWORD})
    refresh_csrf(client)
    # member must complete MFA again
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == "member@example.com").one()
        secret_row = user.mfa_secret_encrypted
    finally:
        db.close()
    from app.crypto import decrypt_secret

    secret = decrypt_secret(secret_row)
    client.post("/api/auth/mfa/verify", json={"code": pyotp.TOTP(secret).now()})
    refresh_csrf(client)
    listed = client.get("/api/admin/users")
    assert listed.status_code == 200
    blocked = client.post(f"/api/admin/users/{member_id}/role", json={"role": "admin"})
    assert blocked.status_code == 403
    get_settings.cache_clear()


def test_avatar_rejects_non_image_and_is_owner_only(client):
    _register_mfa(client, "pic@example.com")
    bad = client.post("/api/auth/avatar", files={"file": ("x.txt", io.BytesIO(b"not-an-image"), "text/plain")})
    assert bad.status_code == 400
    refresh_csrf(client)
    missing = client.get("/api/auth/avatar")
    assert missing.status_code == 404


def test_avatar_reencodes_png_and_stays_private(client):
    png = base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
    )
    _register_mfa(client, "photo@example.com")
    uploaded = client.post("/api/auth/avatar", files={"file": ("photo.png", io.BytesIO(png), "image/png")})
    assert uploaded.status_code == 200, uploaded.text
    refresh_csrf(client)
    shown = client.get("/api/auth/avatar")
    assert shown.status_code == 200
    assert shown.headers["content-type"].startswith("image/jpeg")
    assert shown.content.startswith(b"\xff\xd8\xff")
    assert "no-store" in shown.headers.get("cache-control", "")

    client.post("/api/auth/logout")
    refresh_csrf(client)
    _register_mfa(client, "other@example.com")
    hidden = client.get("/api/auth/avatar")
    assert hidden.status_code == 404


def test_support_cannot_disable_users_and_trial_expiry_shows(client, monkeypatch):
    monkeypatch.setenv("ADMIN_EMAILS", "boss@example.com")
    from app.config import get_settings

    get_settings.cache_clear()
    _register_mfa(client, "trial@example.com")
    client.post("/api/auth/logout")
    refresh_csrf(client)
    _register_mfa(client, "boss@example.com")
    listed = client.get("/api/admin/users?q=trial@example.com")
    user_id = listed.json()["users"][0]["id"]
    granted = client.post(f"/api/admin/users/{user_id}/trial", json={"days": 7, "applications": 3})
    assert granted.status_code == 200, granted.text
    assert granted.json()["user"]["trial"]["active"] is True
    assert granted.json()["user"]["trial"]["label"].startswith("Trial:")
    filtered = client.get("/api/admin/users?q=trial@example.com&trial=active&status=active")
    assert filtered.status_code == 200
    assert filtered.json()["users"][0]["id"] == user_id
    ended = client.post(f"/api/admin/users/{user_id}/trial/end")
    assert ended.status_code == 200, ended.text
    assert ended.json()["user"]["trial"]["label"] == "No trial"
    granted = client.post(f"/api/admin/users/{user_id}/trial", json={"days": 7, "applications": 3})
    assert granted.json()["user"]["trial"]["active"] is True
    role = client.post(f"/api/admin/users/{user_id}/role", json={"role": "support"})
    assert role.status_code == 200

    client.post("/api/auth/logout")
    refresh_csrf(client)
    client.post("/api/auth/login", json={"email": "trial@example.com", "password": PASSWORD})
    refresh_csrf(client)
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == "trial@example.com").one()
        from app.crypto import decrypt_secret

        secret = decrypt_secret(user.mfa_secret_encrypted)
        user.trial_applications_used = 3
        db.commit()
    finally:
        db.close()
    client.post("/api/auth/mfa/verify", json={"code": pyotp.TOTP(secret).now()})
    refresh_csrf(client)
    me = client.get("/api/auth/me").json()["user"]
    assert me["trial"]["expired"] is True
    denied = client.post(f"/api/admin/users/{user_id}/disable")
    assert denied.status_code == 403
    get_settings.cache_clear()


def test_trial_days_and_applications_persist_after_reload(client, monkeypatch):
    monkeypatch.setenv("ADMIN_EMAILS", "trial-admin@example.com")
    from app.config import get_settings

    get_settings.cache_clear()
    _register_mfa(client, "trial-user@example.com")
    client.post("/api/auth/logout")
    refresh_csrf(client)
    _register_mfa(client, "trial-admin@example.com")
    listed = client.get("/api/admin/users?q=trial-user@example.com")
    user_id = listed.json()["users"][0]["id"]
    saved = client.post(f"/api/admin/users/{user_id}/trial", json={"days": 30, "applications": 8})
    assert saved.status_code == 200, saved.text
    assert saved.json()["user"]["trial"]["days"] == 30
    assert saved.json()["user"]["trial"]["application_limit"] == 8
    reloaded = client.get("/api/admin/users?q=trial-user@example.com")
    trial = reloaded.json()["users"][0]["trial"]
    assert trial["days"] == 30
    assert trial["application_limit"] == 8
    rejected = client.post(f"/api/admin/users/{user_id}/trial", json={"days": 0, "applications": 8})
    assert rejected.status_code == 422
    assert rejected.json()["detail"]
    still = client.get("/api/admin/users?q=trial-user@example.com").json()["users"][0]["trial"]
    assert still["days"] == 30
    assert still["application_limit"] == 8
    page = (Path(__file__).resolve().parents[2] / "frontend" / "app" / "admin" / "users" / "page.tsx").read_text()
    assert "user.trial.days" in page
    assert "user.trial.application_limit" in page
    assert "Enter trial days and trial applications as whole numbers of at least 1." in page
    assert "setNote(err instanceof Error ? err.message" in page
    api_source = (Path(__file__).resolve().parents[2] / "frontend" / "lib" / "api.ts").read_text()
    assert "readableError" in api_source
    get_settings.cache_clear()


def test_recovery_codes_can_be_regenerated(client):
    secret, codes = _register_mfa(client, "codes@example.com")
    assert len(codes) == 10
    regen = client.post("/api/auth/mfa/recovery-codes", json={"code": pyotp.TOTP(secret).now()})
    assert regen.status_code == 200, regen.text
    fresh = regen.json()["recovery_codes"]
    assert len(fresh) == 10
    assert fresh != codes

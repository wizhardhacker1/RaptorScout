import pyotp

from tests.conftest import refresh_csrf


PASSWORD = "CorrectHorseBattery1"


def test_register_mfa_login_and_recovery(client):
    r = client.post("/api/auth/register", json={"email": "pilot@example.com", "password": PASSWORD, "full_name": "Ada Pilot"})
    assert r.status_code == 200, r.text
    refresh_csrf(client)

    setup = client.post("/api/auth/mfa/setup")
    assert setup.status_code == 200, setup.text
    secret = setup.json()["secret"]
    assert setup.json()["qr_svg"]
    refresh_csrf(client)

    code = pyotp.TOTP(secret).now()
    verified = client.post("/api/auth/mfa/verify-setup", json={"code": code})
    assert verified.status_code == 200, verified.text
    recovery = verified.json()["recovery_codes"]
    assert len(recovery) == 10
    refresh_csrf(client)

    client.post("/api/auth/logout")
    refresh_csrf(client)

    login = client.post("/api/auth/login", json={"email": "pilot@example.com", "password": PASSWORD})
    assert login.status_code == 200
    assert login.json()["mfa_required"] is True
    refresh_csrf(client)

    bad = client.post("/api/auth/mfa/verify", json={"code": "000000"})
    assert bad.status_code == 401
    refresh_csrf(client)

    ok = client.post("/api/auth/mfa/verify", json={"code": pyotp.TOTP(secret).now()})
    assert ok.status_code == 200, ok.text
    me = client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["user"]["mfa_enabled"] is True

    client.post("/api/auth/logout")
    refresh_csrf(client)
    login = client.post("/api/auth/login", json={"email": "pilot@example.com", "password": PASSWORD})
    assert login.json()["mfa_required"] is True
    refresh_csrf(client)
    rec = client.post("/api/auth/mfa/recovery", json={"code": recovery[0]})
    assert rec.status_code == 200, rec.text
    # one-time use
    client.post("/api/auth/logout")
    refresh_csrf(client)
    client.post("/api/auth/login", json={"email": "pilot@example.com", "password": PASSWORD})
    refresh_csrf(client)
    again = client.post("/api/auth/mfa/recovery", json={"code": recovery[0]})
    assert again.status_code == 401


def test_login_lockout(client):
    client.post("/api/auth/register", json={"email": "lock@example.com", "password": PASSWORD, "full_name": "Lock"})
    refresh_csrf(client)
    client.post("/api/auth/logout")
    refresh_csrf(client)
    for _ in range(5):
        client.post("/api/auth/login", json={"email": "lock@example.com", "password": "wrong-password-12"})
        refresh_csrf(client)
    locked = client.post("/api/auth/login", json={"email": "lock@example.com", "password": PASSWORD})
    assert locked.status_code == 423


def test_csrf_required(client):
    client.headers.pop("X-CSRF-Token", None)
    r = client.post("/api/auth/register", json={"email": "csrf@example.com", "password": PASSWORD})
    assert r.status_code == 403

from datetime import datetime, timedelta, timezone

import pyotp

from app.db import SessionLocal
from app.models import Application, Invoice, Job, User
from app.services.billing import billing_blocks_apply
from tests.conftest import refresh_csrf

PASSWORD = "CorrectHorseBattery1"


def _register_mfa(client, email: str):
    client.post("/api/auth/register", json={"email": email, "password": PASSWORD, "full_name": "Pat"})
    refresh_csrf(client)
    secret = client.post("/api/auth/mfa/setup").json()["secret"]
    refresh_csrf(client)
    client.post("/api/auth/mfa/verify-setup", json={"code": pyotp.TOTP(secret).now()})
    refresh_csrf(client)
    return secret


def _to_offer(client, app_id: str) -> None:
    for status in ("viewed", "interview", "offer"):
        moved = client.post(f"/api/applications/{app_id}/status", json={"status": status})
        assert moved.status_code == 200, moved.text
        refresh_csrf(client)


def _applied_job(email: str) -> str:
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == email).one()
        job = Job(source="fixture", external_id=email, company="Acme", title="Engineer", url="https://example.com/job")
        db.add(job)
        db.flush()
        app = Application(user_id=user.id, job_id=job.id, status="applied")
        db.add(app)
        db.commit()
        return app.id
    finally:
        db.close()


def _login_admin(client, monkeypatch):
    monkeypatch.setenv("ADMIN_EMAILS", "billing-admin@example.com")
    from app.config import get_settings

    get_settings.cache_clear()
    _register_mfa(client, "billing-admin@example.com")


def test_billing_off_until_fee_set_and_hired_creates_invoice(client, monkeypatch):
    _register_mfa(client, "hired@example.com")
    app_id = _applied_job("hired@example.com")
    terms = client.get("/api/billing/terms").json()
    assert terms["enabled"] is False
    _to_offer(client, app_id)
    hired = client.post(f"/api/applications/{app_id}/hired", json={})
    assert hired.status_code == 200, hired.text
    assert hired.json()["invoice"] is None

    client.post("/api/auth/logout")
    refresh_csrf(client)
    _login_admin(client, monkeypatch)
    saved = client.put(
        "/api/admin/billing/settings",
        json={
            "fee_type": "flat",
            "fee_flat_cents": 25000,
            "grace_days": 30,
            "venmo_handle": "@scoutpay",
            "zelle_destination": "pay@example.com",
        },
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["enabled"] is True
    assert "venmo.com/scoutpay" in client.get("/api/admin/billing/settings").json()["venmo_handle"] or saved.json()["venmo_handle"] == "scoutpay"

    client.post("/api/auth/logout")
    refresh_csrf(client)
    secret = None
    client.post("/api/auth/login", json={"email": "hired@example.com", "password": PASSWORD})
    refresh_csrf(client)
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == "hired@example.com").one()
        from app.crypto import decrypt_secret

        secret = decrypt_secret(user.mfa_secret_encrypted)
        user_id = user.id
    finally:
        db.close()
    client.post("/api/auth/mfa/verify", json={"code": pyotp.TOTP(secret).now()})
    refresh_csrf(client)
    blocked = client.post(f"/api/applications/{app_id}/hired", json={})
    assert blocked.status_code in {400, 409}
    refresh_csrf(client)
    accepted = client.post("/api/billing/terms/accept")
    assert accepted.status_code == 200, accepted.text
    refresh_csrf(client)
    app_id = _applied_job_again(user_id)
    _to_offer(client, app_id)
    hired = client.post(f"/api/applications/{app_id}/hired", json={})
    assert hired.status_code == 200, hired.text
    invoice = hired.json()["invoice"]
    assert invoice["amount_due_cents"] == 25000
    assert invoice["venmo_handle"] == "scoutpay"
    assert "venmo.com/scoutpay" in invoice["venmo_link"]
    assert invoice["zelle_destination"] == "pay@example.com"
    assert "<svg" in invoice["venmo_qr_svg"]
    assert "card" not in invoice

    client.post("/api/auth/logout")
    refresh_csrf(client)
    _register_mfa(client, "other-bill@example.com")
    hidden = client.post(f"/api/billing/invoices/{invoice['id']}/sent", json={"reference": "nope"})
    assert hidden.status_code == 404
    from app.config import get_settings

    get_settings.cache_clear()


def _applied_job_again(user_id: str) -> str:
    db = SessionLocal()
    try:
        job = Job(source="fixture", external_id=user_id, company="Acme", title="Engineer", url="https://example.com/job2")
        db.add(job)
        db.flush()
        app = Application(user_id=user_id, job_id=job.id, status="applied")
        db.add(app)
        db.commit()
        return app.id
    finally:
        db.close()


def test_staff_confirm_payment_and_support_cannot_waive(client, monkeypatch):
    _login_admin(client, monkeypatch)
    saved = client.put(
        "/api/admin/billing/settings",
        json={"fee_type": "flat", "fee_flat_cents": 10000, "grace_days": 30, "venmo_handle": "scoutpay", "zelle_destination": "5551234567"},
    )
    assert saved.status_code == 200, saved.text
    client.post("/api/auth/logout")
    refresh_csrf(client)
    _register_mfa(client, "payer@example.com")
    client.post("/api/billing/terms/accept")
    refresh_csrf(client)
    app_id = _applied_job("payer@example.com")
    _to_offer(client, app_id)
    hired = client.post(f"/api/applications/{app_id}/hired", json={})
    assert hired.status_code == 200, hired.text
    invoice_id = hired.json()["invoice"]["id"]
    claimed = client.post(f"/api/billing/invoices/{invoice_id}/sent", json={"reference": "zelle-1"})
    assert claimed.status_code == 200, claimed.text
    assert claimed.json()["status"] == "payment_sent"

    client.post("/api/auth/logout")
    refresh_csrf(client)
    client.post("/api/auth/login", json={"email": "billing-admin@example.com", "password": PASSWORD})
    refresh_csrf(client)
    db = SessionLocal()
    try:
        admin = db.query(User).filter(User.email == "billing-admin@example.com").one()
        from app.crypto import decrypt_secret

        secret = decrypt_secret(admin.mfa_secret_encrypted)
        payer = db.query(User).filter(User.email == "payer@example.com").one()
        payer.role = "support"
        db.commit()
    finally:
        db.close()
    client.post("/api/auth/mfa/verify", json={"code": pyotp.TOTP(secret).now()})
    refresh_csrf(client)
    paid = client.post(f"/api/admin/billing/invoices/{invoice_id}/paid", json={"note": "received"})
    assert paid.status_code == 200, paid.text
    csv_export = client.get("/api/admin/billing/invoices.csv?status=paid")
    assert csv_export.status_code == 200
    assert invoice_id in csv_export.text

    client.post("/api/auth/logout")
    refresh_csrf(client)
    client.post("/api/auth/login", json={"email": "payer@example.com", "password": PASSWORD})
    refresh_csrf(client)
    db = SessionLocal()
    try:
        payer = db.query(User).filter(User.email == "payer@example.com").one()
        from app.crypto import decrypt_secret

        secret = decrypt_secret(payer.mfa_secret_encrypted)
    finally:
        db.close()
    client.post("/api/auth/mfa/verify", json={"code": pyotp.TOTP(secret).now()})
    refresh_csrf(client)
    denied = client.post(f"/api/admin/billing/invoices/{invoice_id}/waive", json={})
    assert denied.status_code == 403
    settings_denied = client.put(
        "/api/admin/billing/settings",
        json={"fee_type": "flat", "fee_flat_cents": 1, "grace_days": 30},
    )
    assert settings_denied.status_code == 403
    from app.config import get_settings

    get_settings.cache_clear()


def test_overdue_invoice_pauses_apply(client, monkeypatch):
    _login_admin(client, monkeypatch)
    client.put(
        "/api/admin/billing/settings",
        json={"fee_type": "flat", "fee_flat_cents": 5000, "grace_days": 30, "venmo_handle": "scoutpay", "zelle_destination": "pay@example.com"},
    )
    client.post("/api/auth/logout")
    refresh_csrf(client)
    _register_mfa(client, "late@example.com")
    client.post("/api/billing/terms/accept")
    refresh_csrf(client)
    app_id = _applied_job("late@example.com")
    _to_offer(client, app_id)
    hired = client.post(f"/api/applications/{app_id}/hired", json={})
    invoice_id = hired.json()["invoice"]["id"]
    db = SessionLocal()
    try:
        invoice = db.get(Invoice, invoice_id)
        invoice.due_at = datetime.now(timezone.utc) - timedelta(days=1)
        db.commit()
        user = db.query(User).filter(User.email == "late@example.com").one()
        assert billing_blocks_apply(db, user) is True
    finally:
        db.close()
    home = client.get("/api/billing").json()
    assert "overdue" in home["warning"].lower()
    from app.config import get_settings

    get_settings.cache_clear()

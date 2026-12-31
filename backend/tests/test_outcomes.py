import io

import pyotp

from app.db import SessionLocal
from app.models import Application, Invoice, Job, User
from tests.conftest import refresh_csrf

PASSWORD = "CorrectHorseBattery1"


def _register_mfa(client, email: str):
    client.post("/api/auth/register", json={"email": email, "password": PASSWORD, "full_name": "Pat"})
    refresh_csrf(client)
    secret = client.post("/api/auth/mfa/setup").json()["secret"]
    refresh_csrf(client)
    client.post("/api/auth/mfa/verify-setup", json={"code": pyotp.TOTP(secret).now()})
    refresh_csrf(client)


def _hired(email: str) -> str:
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == email).one()
        job = Job(source="fixture", external_id=email, company="Acme", title="Engineer", url="https://example.com/job")
        db.add(job)
        db.flush()
        app = Application(user_id=user.id, job_id=job.id, status="applied", match_score=78)
        db.add(app)
        db.commit()
        return app.id
    finally:
        db.close()


def test_profile_choices_status_history_and_review_queue(client):
    _register_mfa(client, "outcomes@example.com")
    saved = client.post(
        "/api/onboarding/profile",
        json={
            "field": "Software",
            "experience_level": "experienced",
            "education": "Bachelor's",
            "work_type": "full-time",
            "location": "Austin",
            "radius_miles": 25,
            "salary_band": "60000-90000",
            "availability": "immediate",
            "notes": "Built APIs",
        },
    )
    assert saved.status_code == 200, saved.text
    app_id = _hired("outcomes@example.com")
    moved = client.post(f"/api/applications/{app_id}/status", json={"status": "interview"})
    assert moved.status_code == 200, moved.text
    history = client.get(f"/api/applications/{app_id}/history").json()
    assert history["history"]
    assert history["status"] == "interview"
    notes = client.get("/api/notifications").json()
    assert any("interview" in str(item).lower() for item in (notes if isinstance(notes, list) else notes.get("notifications", [])))

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == "outcomes@example.com").one()
        job = Job(source="greenhouse", external_id="review-1", company="Acme", title="Analyst", url="https://example.com/r")
        db.add(job)
        db.flush()
        db.add(Application(user_id=user.id, job_id=job.id, status="action_required", match_score=78, action_reason="quality_review"))
        db.commit()
    finally:
        db.close()
    queue = client.get("/api/applications/review-queue")
    assert queue.status_code == 200
    assert any(row["match_score"] == 78 for row in queue.json())
    analytics = client.get("/api/analytics").json()
    assert "score_distribution" in analytics
    assert analytics["hints"]


def test_resume_upload_rejects_macros_and_pause_is_audited(client):
    _register_mfa(client, "upload@example.com")
    bad = client.post("/api/onboarding/resume-upload", files={"file": ("resume.docx", io.BytesIO(b"not-a-zip"), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")})
    assert bad.status_code == 400
    refresh_csrf(client)
    paused = client.post("/api/sources/pauses", json={"source": "greenhouse", "paused": True})
    assert paused.status_code == 200, paused.text
    assert "greenhouse" in paused.json()["paused_sources"]
    log = client.get("/api/sources/apply-log").json()
    assert any(row["action"] == "source_pause" for row in log)


def test_retro_invoice_requires_terms_acceptance(client, monkeypatch):
    monkeypatch.setenv("ADMIN_EMAILS", "retro-admin@example.com")
    from app.config import get_settings

    get_settings.cache_clear()
    _register_mfa(client, "never-accepted@example.com")
    app_id = _hired("never-accepted@example.com")
    hired = client.post(f"/api/applications/{app_id}/status", json={"status": "hired"})
    assert hired.status_code == 200, hired.text
    assert hired.json()["invoice"] is None

    client.post("/api/auth/logout")
    refresh_csrf(client)
    _register_mfa(client, "accepted@example.com")
    accepted_app = _hired("accepted@example.com")
    client.post(f"/api/applications/{accepted_app}/status", json={"status": "hired"})

    client.post("/api/auth/logout")
    refresh_csrf(client)
    _register_mfa(client, "retro-admin@example.com")
    saved = client.put(
        "/api/admin/billing/settings",
        json={"fee_type": "flat", "fee_flat_cents": 15000, "grace_days": 30, "venmo_handle": "scoutpay", "zelle_destination": "pay@example.com"},
    )
    assert saved.status_code == 200, saved.text

    client.post("/api/auth/logout")
    refresh_csrf(client)
    client.post("/api/auth/login", json={"email": "accepted@example.com", "password": PASSWORD})
    refresh_csrf(client)
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == "accepted@example.com").one()
        from app.crypto import decrypt_secret

        secret = decrypt_secret(user.mfa_secret_encrypted)
    finally:
        db.close()
    client.post("/api/auth/mfa/verify", json={"code": pyotp.TOTP(secret).now()})
    refresh_csrf(client)
    assert client.post("/api/billing/terms/accept").status_code == 200

    client.post("/api/auth/logout")
    refresh_csrf(client)
    client.post("/api/auth/login", json={"email": "retro-admin@example.com", "password": PASSWORD})
    refresh_csrf(client)
    db = SessionLocal()
    try:
        admin = db.query(User).filter(User.email == "retro-admin@example.com").one()
        from app.crypto import decrypt_secret

        secret = decrypt_secret(admin.mfa_secret_encrypted)
    finally:
        db.close()
    client.post("/api/auth/mfa/verify", json={"code": pyotp.TOTP(secret).now()})
    refresh_csrf(client)
    result = client.post("/api/admin/billing/invoice-hired")
    assert result.status_code == 200, result.text
    body = result.json()
    assert len(body["created"]) == 1
    assert accepted_app not in body["skipped_no_terms"]
    db = SessionLocal()
    try:
        invoices = db.query(Invoice).all()
        assert len(invoices) == 1
        skipped_user = db.query(User).filter(User.email == "never-accepted@example.com").one()
        assert db.query(Invoice).filter(Invoice.user_id == skipped_user.id).count() == 0
    finally:
        db.close()
    get_settings.cache_clear()

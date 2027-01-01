import io
import zipfile
from datetime import datetime, timezone

import pyotp

from app.audit import audit, verify_chain
from app.db import SessionLocal
from app.models import User
from app.services.apply_alerts import OUTBOX, emit_apply_alert, flush_alerts, sanitize_reason
from app.services.minor_safe import minor_blocked
from app.services.resume_parse import ResumeParseError, parse_resume_bytes
from tests.conftest import refresh_csrf

PASSWORD = "CorrectHorseBattery1"


def _user(client, email="audit@example.com"):
    client.post("/api/auth/register", json={"email": email, "password": PASSWORD, "full_name": "Audit User"})
    refresh_csrf(client)
    secret = client.post("/api/auth/mfa/setup").json()["secret"]
    refresh_csrf(client)
    client.post("/api/auth/mfa/verify-setup", json={"code": pyotp.TOTP(secret).now()})
    refresh_csrf(client)


def test_apply_alerts_batch_quiet_hours_and_sanitize(client):
    OUTBOX.clear()
    _user(client, "alerts@example.com")
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == "alerts@example.com").one()
        user.alert_batch_minutes = 15
        user.notify_prefs = {"email": True, "sms": False, "webhook": False, "events": {"submit_success": True}}
        db.commit()
        emit_apply_alert(db, user, "submit_success", job_title="Engineer", company="Orbit", score=91, materials_link="/pdf/1")
        emit_apply_alert(
            db,
            user,
            "submit_failure",
            job_title="Engineer",
            company="Orbit",
            score=70,
            reason="portal password=super-secret failed",
        )
        db.commit()
        notes = client.get("/api/notifications").json()
        assert any(n["kind"] == "submit_success" for n in notes)
        assert any("score 91" in n["body"] for n in notes)
        assert all("super-secret" not in n["body"] for n in notes)
        assert sanitize_reason("token=abc") == "[redacted]"
        # High volume stays queued until a forced flush batches it.
        assert OUTBOX == []
        flushed = client.post("/api/notifications/flush")
        assert flushed.status_code == 200
        assert flushed.json()["flushed"] >= 1
        assert len(OUTBOX) == 1
        assert "Orbit" in OUTBOX[0]["body"]

        user.quiet_hours_start = "00:00"
        user.quiet_hours_end = "23:59"
        db.commit()
        emit_apply_alert(db, user, "action_required", job_title="Nurse", company="Clinic", score=80, reason="captcha")
        db.commit()
        before = len(OUTBOX)
        assert flush_alerts(db, user, now=datetime.now(timezone.utc)) == 0
        assert len(OUTBOX) == before
        notes = client.get("/api/notifications").json()
        assert any(n["kind"] == "action_required" for n in notes)
    finally:
        db.close()


def test_event_toggle_skips_external_channel(client):
    OUTBOX.clear()
    _user(client, "toggle@example.com")
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == "toggle@example.com").one()
        user.notify_prefs = {"email": True, "events": {"review_queue": False}}
        db.commit()
        emit_apply_alert(db, user, "review_queue", job_title="Analyst", company="North", score=74, reason="below threshold")
        db.commit()
        client.post("/api/notifications/flush")
        assert OUTBOX == []
        notes = client.get("/api/notifications").json()
        assert any(n["kind"] == "review_queue" for n in notes)
    finally:
        db.close()


def test_resume_versions_restore_and_archive(client):
    _user(client, "versions@example.com")
    first = client.put(
        "/api/resume",
        json={
            "headline": "Engineer",
            "summary_html": "<p>One</p>",
            "skills": ["python"],
            "change_note": "first save",
            "experience": [{"title": "Engineer", "company": "Orbit", "dates": "2020", "bullets": ["APIs"]}],
        },
    )
    assert first.status_code == 200, first.text
    second = client.put(
        "/api/resume",
        json={"headline": "Senior Engineer", "summary_html": "<p>Two</p>", "skills": ["python"], "change_note": "second save"},
    )
    assert second.json()["version_number"] == 2
    versions = client.get("/api/resume/versions").json()
    assert versions[0]["version_number"] == 2
    older = [v for v in versions if v["version_number"] == 1][0]
    diff = client.get(f"/api/resume/versions/{versions[0]['id']}/diff").json()
    assert any(change["field"] == "headline" for change in diff["changes"])
    restored = client.post(f"/api/resume/versions/{older['id']}/restore")
    assert restored.json()["version_number"] == 3
    assert client.get("/api/resume").json()["headline"] == "Engineer"

    client.put(
        "/api/preferences",
        json={"target_titles": ["Senior Software Engineer"], "remote_only": True, "min_salary": 0, "match_threshold": 50},
    )
    refresh_csrf(client)
    client.post("/api/jobs/discover")
    apps = client.get("/api/applications").json()
    assert apps
    assert apps[0]["master_version_id"]
    assert apps[0]["pdf_sha256"]
    current = client.get("/api/resume").json()["current_version_id"]
    blocked = client.delete(f"/api/resume/versions/{current}")
    # Current version may or may not be the one referenced after later saves; referenced versions archive.
    referenced = [a["master_version_id"] for a in apps]
    target = referenced[0]
    archived = client.delete(f"/api/resume/versions/{target}")
    assert archived.status_code == 200
    assert archived.json()["archived"] is True
    assert archived.json()["deleted"] is False
    assert blocked.status_code in {200, 404}


def test_audit_chain_and_activity_export(client):
    _user(client, "chain@example.com")
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == "chain@example.com").one()
        audit(db, "credential_decrypt", "greenhouse", user.id, purpose="apply", application_id="app-1", credential_id="cred-1", actor="worker")
        audit(db, "auto_approve", "auto: score 90 >= threshold, checks passed", user.id, purpose="auto_approve", application_id="app-1", actor="system")
        db.commit()
        ok, status = verify_chain(db)
        assert ok, status
        row = db.query(__import__("app.models", fromlist=["AuditLog"]).AuditLog).filter_by(action="credential_decrypt").one()
        row.detail = "tampered"
        db.commit()
        ok, _status = verify_chain(db)
        assert ok is False
    finally:
        db.close()

    # Fresh user for the API view, since the tamper above breaks the global chain.
    client.post("/api/auth/logout")
    refresh_csrf(client)
    _user(client, "chain2@example.com")
    activity = client.get("/api/activity")
    assert activity.status_code == 200, activity.text
    assert activity.json()["items"], activity.text
    filtered = client.get("/api/activity?action=mfa_enabled")
    assert filtered.json()["items"], filtered.text
    assert "password" not in activity.text
    csv = client.get("/api/activity.csv")
    assert csv.status_code == 200
    assert "action" in csv.text


def test_minor_safe_and_resume_parse():
    assert minor_blocked({"title": "Bartender", "description": "evening shifts"})
    assert minor_blocked({"title": "Cashier", "description": "front end"}) == ""
    from pathlib import Path

    pdf = (Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "sample_resume.pdf").read_bytes()
    text = parse_resume_bytes("resume.pdf", pdf)
    assert "Python" in text
    assert "Associate" in text
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        archive.writestr("word/document.xml", "<w:t>Campus job</w:t>")
        archive.writestr("word/vbaProject.bin", "macro")
    try:
        parse_resume_bytes("resume.docx", buf.getvalue())
        raised = False
    except ResumeParseError:
        raised = True
    assert raised

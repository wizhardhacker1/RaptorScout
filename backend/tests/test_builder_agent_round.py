import io
from pathlib import Path

import pyotp

from app.services.probability import interview_probability
from tests.conftest import refresh_csrf

PASSWORD = "CorrectHorseBattery1"
PDF = Path(__file__).resolve().parent / "fixtures" / "sample_resume.pdf"


def _user(client, email: str):
    client.post("/api/auth/register", json={"email": email, "password": PASSWORD, "full_name": "Alex Rivera"})
    refresh_csrf(client)
    secret = client.post("/api/auth/mfa/setup").json()["secret"]
    refresh_csrf(client)
    client.post("/api/auth/mfa/verify-setup", json={"code": pyotp.TOTP(secret).now()})
    refresh_csrf(client)


def test_interview_probability_bands_and_reasons():
    high = interview_probability(
        match_score=92,
        resume={
            "headline": "Python Engineer",
            "skills": ["python", "fastapi"],
            "education": [{"degree": "Bachelor's degree"}],
            "experience": [{"title": "Engineer"}, {"title": "Intern"}],
            "location": "Remote",
            "behavioral_qa": [{"q": "Teamwork", "a": "I helped the team meet a deadline."}],
        },
        job={"title": "Python Engineer", "description": "python fastapi remote team", "location": "Remote", "remote": True, "source": "greenhouse"},
        history=[],
    )
    low = interview_probability(
        match_score=20,
        resume={"headline": "", "skills": [], "education": [], "experience": [], "behavioral_qa": []},
        job={"title": "Nurse", "description": "patient care", "location": "Boston", "remote": False, "source": "indeed"},
        history=[],
    )
    assert high["score"] > low["score"]
    assert high["label"] in {"High", "Possible", "Low"}
    assert high["estimate"] is True
    assert high["reasons"]
    assert low["label"] == "Low"


def test_upload_fills_builder_and_asks_before_overwrite(client):
    _user(client, "builder-upload@example.com")
    first = client.post("/api/onboarding/resume-upload", files={"file": ("resume.pdf", io.BytesIO(PDF.read_bytes()), "application/pdf")})
    assert first.status_code == 200, first.text
    assert first.json()["builder_updated"] is True
    resume = client.get("/api/resume").json()
    assert resume["skills"]
    assert resume["experience"] or resume["education"] or resume["headline"]
    client.put(
        "/api/resume",
        json={
            "headline": "Edited headline",
            "summary_html": "<p>Edited summary.</p>",
            "location": "Remote",
            "email": "builder-upload@example.com",
            "phone": "",
            "website": "",
            "experience": [{"title": "Editor", "company": "Desk", "dates": "2024", "bullets": ["Edited copy"]}],
            "education": [],
            "skills": ["editing"],
            "metrics": [],
            "certifications": [],
            "behavioral_qa": [],
        },
    )
    refresh_csrf(client)
    again = client.post("/api/onboarding/resume-upload", files={"file": ("resume.pdf", io.BytesIO(PDF.read_bytes()), "application/pdf")})
    assert again.json()["needs_choice"] is True
    kept = client.get("/api/resume").json()
    assert kept["headline"] == "Edited headline"
    merged = client.post("/api/resume/upload-choice", json={"mode": "merge"})
    assert merged.status_code == 200, merged.text
    assert merged.json()["headline"] == "Edited headline"
    assert "Python" in merged.json()["skills"] or "editing" in merged.json()["skills"]


def test_improve_requires_configuration_message_in_mock(client):
    _user(client, "improve@example.com")
    client.put(
        "/api/resume",
        json={
            "headline": "Engineer",
            "summary_html": "<p>Builds tools.</p>",
            "experience": [{"title": "Engineer", "company": "Orbit", "dates": "2021", "bullets": ["Built APIs"]}],
            "skills": ["python"],
            "education": [],
            "metrics": [],
            "behavioral_qa": [],
        },
    )
    refresh_csrf(client)
    result = client.post("/api/resume/improve")
    assert result.status_code == 200, result.text
    body = result.json()
    assert body["configured"] is True
    assert body["proposals"]
    assert all("Orbit" not in (item.get("proposed") or "") or "Orbit" in (item.get("original") or "") for item in body["proposals"])


def test_materials_use_registered_identity(client):
    _user(client, "identity@example.com")
    client.put(
        "/api/resume",
        json={
            "headline": "Engineer",
            "summary_html": "<p>Builds tools.</p>",
            "email": "other@example.com",
            "experience": [{"title": "Engineer", "company": "Orbit", "dates": "2021-2026", "bullets": ["Built APIs"]}],
            "skills": ["python"],
            "education": [{"school": "State", "degree": "Associate's degree", "dates": "2020"}],
            "metrics": ["Cut latency"],
            "certifications": ["First aid"],
            "behavioral_qa": [],
        },
    )
    refresh_csrf(client)
    from app.db import SessionLocal
    from app.models import Application, Job, User

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == "identity@example.com").one()
        job = Job(source="greenhouse", external_id="id-1", company="Aether", title="Engineer", description="python", url="https://example.com/j")
        db.add(job)
        db.flush()
        app = Application(user_id=user.id, job_id=job.id, status="action_required", match_score=80, tailored_resume={"full_name": "Parsed Name", "email": "other@example.com"})
        db.add(app)
        db.commit()
        app_id = app.id
    finally:
        db.close()
    review = client.get(f"/api/applications/{app_id}/review")
    assert review.status_code == 200, review.text
    assert review.json()["account_name"] == "Alex Rivera"
    assert review.json()["account_email"] == "identity@example.com"
    assert review.json()["tailored_resume"]["email"] == "identity@example.com"
    assert review.json()["tailored_resume"]["full_name"] == "Alex Rivera"


def test_agent_claim_is_idempotent_and_scoped(client, monkeypatch):
    _user(client, "agent-owner@example.com")
    blocked = client.post("/api/agent-tokens", json={"name": "bot", "expires_days": 7})
    assert blocked.status_code == 403
    client.post("/api/auth/logout")
    refresh_csrf(client)
    monkeypatch.setenv("ADMIN_EMAILS", "agent-admin@example.com")
    from app.config import get_settings

    get_settings.cache_clear()
    _user(client, "agent-admin@example.com")
    created = client.post("/api/admin/agents", json={"name": "bot"})
    assert created.status_code == 200, created.text
    token = created.json()["token"]
    agent_id = created.json()["token_id"]
    from app.db import SessionLocal
    from app.models import Application, Job, User
    import hashlib
    import hmac
    import time

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == "agent-owner@example.com").one()
        user.auto_apply_enabled = True
        job = Job(
            source="greenhouse",
            external_id="ag-1",
            company="Aether",
            title="Engineer",
            url="https://boards.greenhouse.io/aether/jobs/ag-1",
            apply_url="https://boards.greenhouse.io/aether/jobs/ag-1",
            resolved_apply_url="https://boards.greenhouse.io/aether/jobs/ag-1",
            ats_type="greenhouse",
        )
        db.add(job)
        db.flush()
        app = Application(
            user_id=user.id,
            job_id=job.id,
            status="queued",
            match_score=90,
            approved_pdf_sha256="abc",
            pdf_object_key=f"users/{user.id}/packet.pdf",
            cover_letter="Hello",
        )
        db.add(app)
        db.commit()
        app_id = app.id
    finally:
        db.close()

    def sign(body: bytes):
        ts = str(int(time.time() * 1000))
        sig = hmac.new(token.encode(), ts.encode() + b"." + body, hashlib.sha256).hexdigest()
        return {"x-rs-agent-id": agent_id, "x-rs-timestamp": ts, "x-rs-signature": "sha256=" + sig}

    first = client.post("/api/agent/claim", content=b"", headers=sign(b""))
    assert first.status_code == 200, first.text
    assert first.json()["application_id"] == app_id
    assert first.json()["profile"]["email"] == "agent-owner@example.com"
    assert "password" not in first.text
    second = client.post("/api/agent/claim", content=b"", headers=sign(b""))
    assert second.status_code == 200, second.text
    assert second.json()["application_id"] == app_id

    other = client.post("/api/admin/agents", json={"name": "other"}).json()
    body = f'{{"application_id":"{app_id}","status":"applied"}}'.encode()
    ts = str(int(time.time() * 1000))
    sig = hmac.new(other["token"].encode(), ts.encode() + b"." + body, hashlib.sha256).hexdigest()
    denied = client.post(
        "/api/agent/result",
        content=body,
        headers={"x-rs-agent-id": other["token_id"], "x-rs-timestamp": ts, "x-rs-signature": "sha256=" + sig, "content-type": "application/json"},
    )
    assert denied.status_code == 409

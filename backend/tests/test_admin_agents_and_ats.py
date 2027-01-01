import hashlib
import hmac
import time

import pyotp

from app.services.resolve import resolve_job
from tests.conftest import refresh_csrf

PASSWORD = "CorrectHorseBattery1"


def _user(client, email: str, name: str = "Alex Rivera"):
    client.post("/api/auth/register", json={"email": email, "password": PASSWORD, "full_name": name})
    refresh_csrf(client)
    secret = client.post("/api/auth/mfa/setup").json()["secret"]
    refresh_csrf(client)
    client.post("/api/auth/mfa/verify-setup", json={"code": pyotp.TOTP(secret).now()})
    refresh_csrf(client)


def _admin(client, monkeypatch, email: str):
    monkeypatch.setenv("ADMIN_EMAILS", email)
    from app.config import get_settings

    get_settings.cache_clear()
    _user(client, email, "Admin")


def test_users_and_support_cannot_manage_agents(client, monkeypatch):
    _user(client, "member-agent@example.com")
    assert client.post("/api/agent-tokens", json={"name": "mine"}).status_code == 403
    assert client.get("/api/agent-connection").status_code == 403
    assert client.get("/api/admin/agents").status_code == 403

    client.post("/api/auth/logout")
    refresh_csrf(client)
    _admin(client, monkeypatch, "agents-admin@example.com")
    member = client.get("/api/admin/users?q=member-agent").json()["users"][0]
    role = client.post(f"/api/admin/users/{member['id']}/role", json={"role": "support"})
    assert role.status_code == 200, role.text
    client.post("/api/auth/logout")
    refresh_csrf(client)
    client.post("/api/auth/login", json={"email": "member-agent@example.com", "password": PASSWORD})
    refresh_csrf(client)
    # Support still has to finish MFA login; role check is enough on the admin agents route after a fresh admin session.
    client.post("/api/auth/logout")
    refresh_csrf(client)
    _user(client, "support-login@example.com")
    # Recreate support by admin assignment below if login path needs MFA. Use DB role for the support denial.
    from app.db import SessionLocal
    from app.models import User

    db = SessionLocal()
    try:
        support = db.query(User).filter(User.email == "support-login@example.com").one()
        support.role = "support"
        db.commit()
    finally:
        db.close()
    assert client.get("/api/admin/agents").status_code == 403
    assert client.post("/api/admin/agents", json={"name": "Nope"}).status_code == 403


def test_admin_agent_scope_pause_and_opt_in(client, monkeypatch):
    _user(client, "opted@example.com")
    from app.db import SessionLocal
    from app.models import Application, Job, User

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == "opted@example.com").one()
        user.auto_apply_enabled = True
        job = Job(
            source="adzuna",
            external_id="7001",
            company="Helio Works",
            title="Senior Software Engineer",
            url="https://www.adzuna.com/details/7001",
            apply_url="https://boards.greenhouse.io/helioworks/jobs/7001",
            resolved_apply_url="https://boards.greenhouse.io/helioworks/jobs/7001",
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
            pdf_object_key="users/opted/packet.pdf",
        )
        db.add(app)
        db.commit()
        app_id = app.id
        user_id = user.id
    finally:
        db.close()

    client.post("/api/auth/logout")
    refresh_csrf(client)
    _admin(client, monkeypatch, "scope-admin@example.com")
    created = client.post("/api/admin/agents", json={"name": "Grok Bot"})
    assert created.status_code == 200, created.text
    assert "Token:" in created.json()["instructions"]
    agent_id = created.json()["token_id"]
    token = created.json()["token"]

    limited = client.put(f"/api/admin/agents/{agent_id}/policy", json={"allowed_user_ids": ["someone-else"], "allowed_boards": []})
    assert limited.status_code == 200, limited.text

    def sign(secret: str, ident: str, body: bytes = b""):
        ts = str(int(time.time() * 1000))
        sig = hmac.new(secret.encode(), ts.encode() + b"." + body, hashlib.sha256).hexdigest()
        return {"x-rs-agent-id": ident, "x-rs-timestamp": ts, "x-rs-signature": "sha256=" + sig}

    missed = client.post("/api/agent/claim", content=b"", headers=sign(token, agent_id))
    assert missed.status_code == 200, missed.text
    assert missed.json()["job"] is None

    client.put(f"/api/admin/agents/{agent_id}/policy", json={"allowed_user_ids": [user_id], "allowed_boards": ["greenhouse"]})
    claimed = client.post("/api/agent/claim", content=b"", headers=sign(token, agent_id))
    assert claimed.status_code == 200, claimed.text
    assert claimed.json()["application_id"] == app_id
    assert claimed.json()["job"]["ats_type"] == "greenhouse"
    assert claimed.json()["job"]["resolved_apply_url"].startswith("https://boards.greenhouse.io/")
    assert claimed.json()["job"]["form_fields"]["email"] == "email"
    assert "password" not in claimed.text

    paused = client.post(f"/api/admin/agents/{agent_id}/pause")
    assert paused.json()["status"] == "Paused"
    blocked = client.post("/api/agent/heartbeat", content=b"", headers=sign(token, agent_id))
    assert blocked.status_code == 403

    listed = client.get("/api/admin/agents").json()["agents"]
    row = next(item for item in listed if item["id"] == agent_id)
    assert row["packets_claimed"] == 1


def test_resolution_uses_recorded_catalog_only():
    greenhouse = resolve_job(
        {
            "source": "adzuna",
            "external_id": "7001",
            "company": "Helio Works",
            "title": "Senior Software Engineer",
            "url": "https://www.adzuna.com/details/7001",
            "apply_url": "https://www.adzuna.com/details/7001",
        }
    )
    assert greenhouse["ats_type"] == "greenhouse"
    assert greenhouse["needs_login"] is False
    assert "greenhouse.io" in greenhouse["resolved_apply_url"]

    login = resolve_job(
        {
            "source": "linkedin",
            "company": "Helio Works",
            "title": "Staff Engineer",
            "url": "https://www.linkedin.com/jobs/view/222",
            "apply_url": "https://www.linkedin.com/jobs/view/222",
        }
    )
    assert login["needs_login"] is True
    assert login["ats_type"] == ""

    workday = resolve_job(
        {
            "source": "indeed",
            "company": "Northwind Clinics",
            "title": "Registered Nurse",
            "url": "https://www.indeed.com/viewjob?jk=1",
            "apply_url": "https://www.indeed.com/viewjob?jk=1",
        }
    )
    assert workday["ats_type"] == "workday"
    assert workday["guest_apply"] is True
    assert workday["needs_login"] is False


def test_discovery_marks_login_only_jobs(client):
    _user(client, "resolve@example.com")
    client.put(
        "/api/resume",
        json={
            "headline": "Senior Software Engineer",
            "summary_html": "<p>Ships systems.</p>",
            "location": "Remote",
            "email": "resolve@example.com",
            "phone": "",
            "website": "",
            "experience": [{"title": "Senior Software Engineer", "company": "Orbit", "dates": "2020-2026", "bullets": ["APIs"]}],
            "education": [],
            "skills": ["python", "fastapi", "postgresql"],
            "metrics": [],
            "behavioral_qa": [],
        },
    )
    refresh_csrf(client)
    client.put(
        "/api/preferences",
        json={
            "target_titles": ["Senior Software Engineer"],
            "remote_only": True,
            "locations": [],
            "min_salary": 0,
            "company_blacklist": [],
            "match_threshold": 40,
            "daily_apply_cap": 10,
            "auto_apply": True,
        },
    )
    refresh_csrf(client)
    discovered = client.post("/api/jobs/discover")
    assert discovered.status_code == 200, discovered.text
    apps = client.get("/api/applications").json()
    adzuna = [row for row in apps if row["job"]["source"] == "adzuna"]
    assert adzuna
    assert adzuna[0]["job"]["ats_type"] == "greenhouse"
    assert adzuna[0]["job"]["apply_label"] == "Applying via Greenhouse (employer site)"
    remote = [row for row in apps if row["job"]["source"] == "remotive"]
    assert remote
    assert remote[0]["status"] == "needs_login"
    assert remote[0]["action_reason"] == "Needs login (extension coming)"

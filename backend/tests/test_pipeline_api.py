import pyotp

from tests.conftest import refresh_csrf

PASSWORD = "CorrectHorseBattery1"


def _onboard(client):
    client.post("/api/auth/register", json={"email": "ops@example.com", "password": PASSWORD, "full_name": "Ops User"})
    refresh_csrf(client)
    secret = client.post("/api/auth/mfa/setup").json()["secret"]
    refresh_csrf(client)
    client.post("/api/auth/mfa/verify-setup", json={"code": pyotp.TOTP(secret).now()})
    refresh_csrf(client)
    client.put(
        "/api/resume",
        json={
            "headline": "Senior Software Engineer",
            "summary_html": "<p>Ships reliable systems.</p><script>alert(1)</script>",
            "location": "Remote",
            "email": "ops@example.com",
            "phone": "555-0100",
            "website": "",
            "experience": [
                {
                    "title": "Senior Software Engineer",
                    "company": "Orbit",
                    "dates": "2020-2026",
                    "bullets": ["Built FastAPI services"],
                }
            ],
            "education": [{"school": "State", "degree": "B.S. CS", "dates": "2016"}],
            "skills": ["python", "fastapi", "postgresql", "typescript", "docker"],
            "metrics": ["Cut p95 latency 40%"],
            "behavioral_qa": [{"q": "Conflict?", "a": "Align on outcomes."}],
        },
    )
    refresh_csrf(client)
    resume = client.get("/api/resume").json()
    assert "<script>" not in resume["summary_html"]
    client.put(
        "/api/preferences",
        json={
            "target_titles": ["Senior Software Engineer"],
            "remote_only": True,
            "locations": [],
            "min_salary": 150000,
            "company_blacklist": ["Blacklisted Corp"],
            "match_threshold": 85,
            "daily_apply_cap": 10,
            "greenhouse_boards": [],
            "lever_companies": [],
            "ashby_boards": [],
            "auto_apply": False,
            "review_queue_enabled": True,
        },
    )
    refresh_csrf(client)


def test_discovery_tailor_pdf_and_tracker(client):
    _onboard(client)
    disc = client.post("/api/jobs/discover")
    assert disc.status_code == 200, disc.text
    assert disc.json()["created"] >= 1
    apps = client.get("/api/applications").json()
    assert apps
    match = [a for a in apps if a["job"]["company"] == "Aether Propulsion" and a["job"]["source"] == "fixture"][0]
    assert match["match_score"] >= 85
    assert match["pdf_object_key"]
    pdf = client.get(f"/api/applications/{match['id']}/pdf/download")
    assert pdf.status_code == 200
    assert pdf.content.startswith(b"%PDF")
    # IDOR: other user cannot read
    client.post("/api/auth/logout")
    refresh_csrf(client)
    client.post("/api/auth/register", json={"email": "other@example.com", "password": PASSWORD, "full_name": "Other"})
    refresh_csrf(client)
    stolen = client.get(f"/api/applications/{match['id']}")
    assert stolen.status_code == 404


def test_auto_apply_requires_mfa(client):
    client.post("/api/auth/register", json={"email": "nomfa@example.com", "password": PASSWORD, "full_name": "No MFA"})
    refresh_csrf(client)
    r = client.put(
        "/api/preferences",
        json={
            "target_titles": ["Engineer"],
            "remote_only": True,
            "locations": [],
            "min_salary": 0,
            "company_blacklist": [],
            "match_threshold": 85,
            "daily_apply_cap": 5,
            "greenhouse_boards": [],
            "lever_companies": [],
            "ashby_boards": [],
            "auto_apply": True,
            "review_queue_enabled": True,
        },
    )
    assert r.status_code == 403

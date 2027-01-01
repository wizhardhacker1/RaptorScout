import io
from pathlib import Path

import pyotp

from tests.conftest import refresh_csrf
from tests.make_resume_pdf import write_resume_pdf

PASSWORD = "CorrectHorseBattery1"
PDF = Path(__file__).resolve().parent / "fixtures" / "realistic_resume.pdf"

BULLETS = [
    "Built the daily intake board used by 14 coordinators.",
    "Cut referral handoff time from 3 days to 1 day.",
    "Trained 9 new coordinators on the intake checklist.",
    "Wrote the escalation path for missed referrals.",
    "Reviewed 40 charts each week for missing consent forms.",
    "Kept the on-call roster current for nights and weekends.",
    "Led the Friday staffing huddle for two clinic sites.",
    "Maintained the appointment template for 6 providers.",
    "Reduced double-booked slots by 18 percent.",
    "Published the weekly no-show report.",
    "Documented the reminder script used by the front desk.",
    "Coordinated interpreter requests for Spanish visits.",
    "Shipped the dashboard used by both clinic sites.",
    "Added a missing-consent flag for the morning huddle.",
]


def _user(client, email: str):
    client.post("/api/auth/register", json={"email": email, "password": PASSWORD, "full_name": "Jordan Hale"})
    refresh_csrf(client)
    secret = client.post("/api/auth/mfa/setup").json()["secret"]
    refresh_csrf(client)
    client.post("/api/auth/mfa/verify-setup", json={"code": pyotp.TOTP(secret).now()})
    refresh_csrf(client)


def _blob(payload: dict) -> str:
    resume = payload.get("tailored_resume") or {}
    parts = [
        resume.get("full_name") or "",
        resume.get("headline") or "",
        resume.get("summary_html") or "",
        resume.get("phone") or "",
        resume.get("location") or "",
        " ".join(resume.get("skills") or []),
        " ".join(resume.get("certifications") or []),
        " ".join(
            f"{item.get('title', '')} {item.get('company', '')} {' '.join(item.get('bullets') or [])}"
            for item in resume.get("experience") or []
        ),
        " ".join(f"{item.get('degree', '')} {item.get('school', '')}" for item in resume.get("education") or []),
        " ".join(
            f"{item.get('name', '')} {' '.join(item.get('bullets') or [])}"
            for item in resume.get("projects") or []
        ),
    ]
    return " ".join(parts)


def test_existing_card_materials_refresh_after_resume_upload(client):
    write_resume_pdf(PDF)
    _user(client, "materials-refresh@example.com")
    client.put(
        "/api/resume",
        json={
            "headline": "Clinic coordinator",
            "summary_html": "<p>Early profile.</p>",
            "location": "",
            "email": "materials-refresh@example.com",
            "phone": "",
            "website": "",
            "experience": [],
            "education": [],
            "skills": ["scheduling"],
            "metrics": [],
            "certifications": [],
            "projects": [],
            "behavioral_qa": [],
        },
    )
    refresh_csrf(client)
    client.put(
        "/api/preferences",
        json={
            "target_titles": ["Clinic Operations Lead"],
            "remote_only": True,
            "locations": [],
            "min_salary": 0,
            "company_blacklist": [],
            "match_threshold": 10,
            "daily_apply_cap": 10,
            "auto_apply": False,
        },
    )
    refresh_csrf(client)
    discovered = client.post("/api/jobs/discover")
    assert discovered.status_code == 200, discovered.text
    apps = client.get("/api/applications").json()
    assert apps
    card_id = apps[0]["id"]
    before = client.get(f"/api/applications/{card_id}/review").json()
    assert "14 coordinators" not in _blob(before)

    uploaded = client.post(
        "/api/onboarding/resume-upload",
        files={"file": ("realistic_resume.pdf", io.BytesIO(PDF.read_bytes()), "application/pdf")},
    )
    assert uploaded.status_code == 200, uploaded.text
    if uploaded.json().get("needs_choice"):
        refresh_csrf(client)
        chosen = client.post("/api/resume/upload-choice", json={"mode": "replace"})
        assert chosen.status_code == 200, chosen.text

    resume = client.get("/api/resume").json()
    resume["headline"] = "Clinic Operations Lead"
    refresh_csrf(client)
    saved = client.put("/api/resume", json={**resume, "change_note": "Edited builder headline"})
    assert saved.status_code == 200, saved.text

    after = client.get(f"/api/applications/{card_id}/review").json()
    blob = _blob(after)
    for bullet in BULLETS:
        assert bullet in blob, bullet
    assert after["tailored_resume"].get("requirements_match") is not None
    assert "Northline Health" in blob
    assert "Brightpath Clinics" in blob
    assert "State University" in blob
    assert "Certified Medical Assistant" in blob
    assert "Clinic Operations Lead" in blob
    assert "Scheduling Analyst" in blob
    assert "python" in blob
    assert "Clinic intake dashboard" in blob
    assert "Shipped the dashboard used by both clinic sites." in blob
    assert "Added a missing-consent flag for the morning huddle." in blob
    assert "Bachelor's degree" in blob
    assert after["generated_from"]["version_number"]
    assert after["generated_from"]["generated_at"]
    assert after["can_regenerate"] is True

    from app.services.storage import get_pdf
    from pypdf import PdfReader

    pdf = get_pdf(client.get("/api/applications").json()[0]["pdf_object_key"])
    pdf_text = "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(pdf)).pages)
    for bullet in BULLETS:
        assert bullet in pdf_text, bullet
    for fact in ("Northline Health", "Brightpath Clinics", "State University", "Certified Medical Assistant", "Clinic intake dashboard", "python", "scheduling"):
        assert fact in pdf_text, fact

    refresh_csrf(client)
    again = client.post("/api/jobs/discover")
    assert again.status_code == 200, again.text
    newest = client.get("/api/applications").json()
    fresh_id = newest[0]["id"]
    fresh = client.get(f"/api/applications/{fresh_id}/review").json()
    fresh_blob = _blob(fresh)
    for bullet in BULLETS:
        assert bullet in fresh_blob, bullet

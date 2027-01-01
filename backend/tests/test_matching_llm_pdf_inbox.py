from app.llm.provider import MockLLMProvider, get_llm_provider
from app.services.inbox import classify_email, extract_verification_links
from app.services.matching import score_job
from app.services.pdf import generate_resume_pdf
from app.services.tailor import tailor_resume
from app.security import hmac_sha256_hex, verify_hmac_signature


RESUME = {
    "full_name": "Ada Pilot",
    "headline": "Senior Software Engineer",
    "summary_html": "<p>Builder of reliable systems.</p>",
    "location": "Remote",
    "email": "ada@example.com",
    "phone": "555-0100",
    "website": "",
    "experience": [{"title": "Senior Software Engineer", "company": "Orbit", "dates": "2020-2026", "bullets": ["Shipped APIs"]}],
    "education": [{"school": "State", "degree": "B.S. CS", "dates": "2016"}],
    "skills": ["python", "fastapi", "postgresql", "typescript", "docker"],
    "metrics": ["Cut p95 latency 40%"],
    "behavioral_qa": [],
}

PREFS = {
    "target_titles": ["Senior Software Engineer"],
    "remote_only": True,
    "locations": [],
    "min_salary": 150000,
    "company_blacklist": ["Blacklisted Corp"],
    "match_threshold": 85,
}

JOB = {
    "title": "Senior Software Engineer",
    "company": "Aether Propulsion",
    "location": "Remote",
    "remote": True,
    "salary_min": 170000,
    "salary_max": 210000,
    "description": "python fastapi postgresql typescript docker aws",
}


def test_match_scoring_and_blacklist():
    score, explanation = score_job(RESUME, PREFS, JOB)
    assert score >= 85
    assert any("Composite match score" in line for line in explanation)
    blocked, why = score_job(RESUME, PREFS, {**JOB, "company": "Blacklisted Corp"})
    assert blocked == 0
    assert "blacklisted" in why[0].lower()


def test_mock_llm_tailoring():
    provider = get_llm_provider()
    assert isinstance(provider, MockLLMProvider)
    tailored = tailor_resume(RESUME, JOB)
    assert "summary_html" in tailored
    assert tailored["skills"]
    a = provider.complete("Tailor resume for job A")
    b = provider.complete("Tailor resume for job A")
    assert a == b


def test_pdf_generation():
    pdf = generate_resume_pdf(RESUME, JOB)
    assert pdf.startswith(b"%PDF")
    assert len(pdf) > 500


def test_pdf_html_has_no_weasyprint_and_blocks_remote_assets():
    from app.services.pdf import render_resume_html
    from app.services.pdf_chromium import _allow_request

    html = render_resume_html({**RESUME, "summary_html": "<p>Safe</p><img src='https://evil.example/x.png'>", "cover_letter": "I build reliable systems."}, JOB)
    assert "weasyprint" not in html.lower()
    assert "Cover" not in html or "Dear" in html
    assert "Dear" in html
    assert "Experience" in html
    assert _allow_request("data:image/png;base64,aaa")
    assert not _allow_request("https://evil.example/x.png")
    assert not _allow_request("http://127.0.0.1/")
    pdf = generate_resume_pdf({**RESUME, "summary_html": "<p>Safe</p><img src='https://evil.example/x.png'>"}, JOB)
    assert pdf.startswith(b"%PDF")


def test_inbox_classification_and_allowlist():
    assert classify_email("Interview availability", "Can we schedule a call?") == "interview"
    assert classify_email("Update", "Unfortunately we are not moving forward") == "rejection"
    assert classify_email("Verify", "Please confirm your email") == "verification"
    links = extract_verification_links(
        "Click https://boards.greenhouse.io/verify/abc and https://evil.example/phish",
        ["greenhouse.io", "lever.co"],
    )
    assert links == ["https://boards.greenhouse.io/verify/abc"]


def test_webhook_signature():
    secret = "test-inbox-secret"
    body = b'{"recipient":"a@b"}'
    ts = "1700000000"
    sig = hmac_sha256_hex(secret, ts.encode() + b"." + body)
    assert verify_hmac_signature(secret, ts.encode() + b"." + body, "sha256=" + sig)
    assert not verify_hmac_signature(secret, ts.encode() + b"." + body, "sha256=" + "0" * 64)

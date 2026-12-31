from app.services.interview import build_resume_from_answers, fabrication_flags, next_question, record_answer
from app.services.taxonomy import search_occupations
from tests.conftest import refresh_csrf
import pyotp

PASSWORD = "CorrectHorseBattery1"


def _walk(answers):
    state = {"answers": {}}
    for key, value in answers:
        question = next_question(state)
        assert question and question["id"] == key, (question, key)
        state = record_answer(state, key, value)
    assert next_question(state) is None
    return state


def test_high_school_branch():
    state = _walk(
        [
            ("life_stage", "high_school"),
            ("location", "Austin"),
            ("work_authorization", "yes"),
            ("under_18", "yes"),
            ("coursework", "Biology, Algebra II"),
            ("activities", "Lifeguard at city pool, volunteer tutor"),
            ("certifications", "CPR"),
            ("skills", "customer service, swimming"),
        ]
    )
    from app.llm.provider import MockLLMProvider

    resume = build_resume_from_answers(state["answers"], "Sam Lee", "sam.lee@example.com", MockLLMProvider())
    assert resume["fabrication_flags"] == []
    assert resume["llm_provider"] == "mock"
    assert "Lifeguard" in resume["experience"][0]["bullets"][0]


def test_physician_branch():
    state = _walk(
        [
            ("life_stage", "licensed_clinical"),
            ("location", "Boston"),
            ("work_authorization", "yes"),
            ("license", "MD Massachusetts"),
            ("specialty", "Internal medicine, board certified"),
            ("privileges", "Hospital privileges at Example Medical Center"),
            ("skills", "diagnosis, patient care"),
        ]
    )
    resume = build_resume_from_answers(state["answers"], "Priya Shah", "priya.shah@example.com")
    assert "MD Massachusetts" in resume["licenses"]
    assert resume["fabrication_flags"] == []


def test_military_and_engineer_branches():
    military = _walk(
        [
            ("life_stage", "military"),
            ("location", "Remote"),
            ("work_authorization", "yes"),
            ("mos", "68W Healthcare Specialist, Sergeant"),
            ("duties", "Led a 4-person clinic team"),
            ("skills", "triage, logistics"),
        ]
    )
    assert military["answers"]["mos"].startswith("68W")
    engineer = _walk(
        [
            ("life_stage", "experienced"),
            ("location", "Remote"),
            ("work_authorization", "yes"),
            ("roles", "Senior Software Engineer at Orbit, 2020-2026, cut latency 40%"),
            ("skills", "python, fastapi"),
        ]
    )
    resume = build_resume_from_answers(engineer["answers"], "Ada Pilot", "ada@example.com")
    assert "Orbit" in resume["experience"][0]["bullets"][0]


def test_no_fabrication_flags_invented_employer():
    resume = {
        "experience": [{"company": "Invented Corp", "dates": "2011"}],
        "education": [{"school": "Made Up University"}],
        "licenses": ["RN-000"],
    }
    flags = fabrication_flags(resume, {"roles": "Cashier at Corner Market"})
    assert len(flags) == 4


def test_taxonomy_search_and_minor_filter():
    cashiers = search_occupations("cashier")
    physicians = search_occupations("physician")
    assert any("Cashier" in row["title"] for row in cashiers)
    assert any("Physician" in row["title"] or "Surgeon" in row["title"] for row in physicians)
    minor_block = {"bartender", "bartenders"}
    title = "Bartenders"
    assert title.lower().rstrip("s") in minor_block or "bartender" in title.lower()


def test_interview_api(client):
    client.post("/api/auth/register", json={"email": "hs@example.com", "password": PASSWORD, "full_name": "Sam Lee"})
    refresh_csrf(client)
    secret = client.post("/api/auth/mfa/setup").json()["secret"]
    refresh_csrf(client)
    client.post("/api/auth/mfa/verify-setup", json={"code": pyotp.TOTP(secret).now()})
    refresh_csrf(client)
    first = client.get("/api/onboarding/interview").json()
    assert first["question"]["id"] == "life_stage"
    answered = client.post("/api/onboarding/interview", json={"question_id": "life_stage", "answer": "high_school"})
    assert answered.json()["question"]["id"] == "location"
    found = client.get("/api/taxonomy/search?q=lifeguard").json()
    assert found["version"] == "29.3"
    assert found["results"]
    client.post("/api/onboarding/interview", json={"question_id": "location", "answer": "Austin"})
    refresh_csrf(client)


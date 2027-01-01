from app.services.candidate_graph import PARSER_VERSION, reparse_stored_resume
from app.services.geocode import normalize_location
from app.services.career_profiles import keyword_suggestions


class _Resume:
    uploaded_text = (
        "Jordan Hale\nAustin, TX\nExperience\n"
        "Clinic Operations Lead\nNorthline Health\nJan 2021 - Present\n"
        "- Built the daily intake board.\n"
        "Education\nBachelor's degree | State University | 2018\nSkills\nscheduling\n"
    )
    uploaded_profile = {}
    experience = [{"title": "Clinic Operations Lead", "company": "", "dates": "", "bullets": ["Built the daily intake board."]}]
    education = []
    skills = ["scheduling", "manual skill"]
    certifications = []
    projects = []
    location = ""
    parser_version = 0


def test_location_normalization_drops_street_and_finds_zip():
    parsed = normalize_location("100 Congress Ave, Austin, TX 78701")
    assert parsed["city"] == "Austin"
    assert parsed["state"] == "TX"
    assert parsed["zip"] == "78701"
    assert "Congress" not in parsed["label"]
    assert parsed["lat"] and parsed["lon"]


def test_backfill_reparse_fills_company_and_dates_without_dropping_manual_skill():
    resume = _Resume()
    assert reparse_stored_resume(resume) is True
    assert resume.experience[0]["company"] == "Northline Health"
    assert "2021" in resume.experience[0]["dates"]
    assert "manual skill" in resume.skills
    assert resume.parser_version == PARSER_VERSION


def test_keyword_profile_suggestions_are_grounded():
    suggestions = keyword_suggestions("Clinic Operations Lead Northline Health intake scheduling")
    names = {item["profile"] for item in suggestions}
    assert "Healthcare" in names or "Operations" in names
    assert all(item["reason"] for item in suggestions)

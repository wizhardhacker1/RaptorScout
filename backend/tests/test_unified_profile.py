from app.services.profile_merge import apply_resume_parse, merge_value
from app.services.requirements import map_requirements
from app.services.target_roles import match_role, normalize_roles, search_queries


class _Resume:
    headline = "Clinic Operations Lead"
    summary_html = "<p>User summary</p>"
    location = ""
    email = ""
    phone = ""
    website = ""
    experience = [{"title": "Clinic Operations Lead", "company": "Northline Health", "bullets": ["Built intake"]}]
    education = []
    skills = ["scheduling"]
    certifications = []
    projects = []
    field_provenance = {"headline": "user-entered", "summary_html": "user-entered", "skills": "user-entered"}
    profile_suggestions = {}


def test_reparse_fills_empty_fields_and_does_not_overwrite_user_entered():
    resume = _Resume()
    suggestions = apply_resume_parse(
        resume,
        {
            "headline": "Parsed headline",
            "summary": "Parsed summary",
            "location": "Austin, TX",
            "skills": ["python"],
            "experience": [],
        },
    )
    assert resume.headline == "Clinic Operations Lead"
    assert resume.summary_html == "<p>User summary</p>"
    assert resume.location == "Austin, TX"
    assert resume.skills == ["scheduling"]
    assert suggestions["headline"] == "Parsed headline"
    value, source, suggest = merge_value("Mine", "Parsed", "user-entered", "resume-parsed")
    assert value == "Mine" and source == "user-entered" and suggest


def test_target_roles_match_and_search_each_role():
    roles = normalize_roles(
        [
            {"title": "Cisco network engineer", "keywords": ["CCNA"], "seniority": "mid"},
            {"title": "Security analyst", "keywords": ["SIEM"]},
        ]
    )
    matched, hits = match_role(roles, {"title": "Network Engineer", "description": "Cisco routing and CCNA required"})
    assert matched == "Cisco network engineer"
    assert hits > 0
    queries = search_queries({"target_roles": roles})
    assert any("Cisco network engineer" in query for query in queries)
    assert any("Security analyst" in query for query in queries)


def test_requirements_never_mark_missing_skills_as_met():
    mapped = map_requirements(
        [{"kind": "certification", "text": "CCNA", "level": "required"}, {"kind": "skill", "text": "Python", "level": "required"}],
        {"skills": ["Python"], "certifications": [], "experience": [], "education": []},
    )
    by_text = {item["text"]: item["status"] for item in mapped}
    assert by_text["Python"] == "met"
    assert by_text["CCNA"] == "gap"

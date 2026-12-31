from __future__ import annotations

from typing import Any

LIFE_STAGES = [
    "high_school",
    "college",
    "entry_level",
    "experienced",
    "career_changer",
    "executive",
    "licensed_clinical",
    "returning",
    "military",
]

COMMON = [
    ("life_stage", "Which life stage fits you best?"),
    ("location", "Where do you want to work? City, region, or remote."),
    ("work_authorization", "Are you authorized to work in the locations you listed?"),
]

BRANCH = {
    "high_school": [
        ("under_18", "Are you under 18?"),
        ("coursework", "What classes or programs are you taking?"),
        ("activities", "Any clubs, sports, volunteering, or paid odd jobs such as babysitting or lawn care?"),
        ("certifications", "Any certifications, such as CPR or a food handler card?"),
    ],
    "college": [
        ("coursework", "What are you studying, and which courses matter most?"),
        ("gpa", "GPA is optional. Share it only if you want it on the resume."),
        ("activities", "Internships, labs, clubs, or campus jobs?"),
        ("certifications", "Any licenses or certifications?"),
    ],
    "licensed_clinical": [
        ("license", "Which license do you hold, and in which state? License number is optional."),
        ("specialty", "Specialty, board certification, residency, or fellowship?"),
        ("privileges", "Hospital privileges, publications, or clinical roles to include?"),
    ],
    "military": [
        ("mos", "What was your MOS, rating, or specialty, and your rank?"),
        ("duties", "Describe the work in civilian terms: team size, equipment, outcomes."),
    ],
    "executive": [
        ("scope", "What P&L, budget, or team size did you own?"),
        ("roles", "List recent roles with one impact metric each."),
    ],
    "experienced": [
        ("roles", "List roles with employer, dates, and one impact metric each. Only include facts you provide."),
    ],
    "entry_level": [
        ("roles", "Any jobs, internships, or projects? Include employer and dates only if you have them."),
    ],
    "career_changer": [
        ("transferable", "Which past roles and skills should carry into the new field?"),
        ("roles", "List roles with employer, dates, and outcomes you can document."),
    ],
    "returning": [
        ("gap", "What should the resume say about the time away, if anything?"),
        ("roles", "List roles before the gap, with employer and dates you can confirm."),
    ],
}


def next_question(state: dict[str, Any]) -> dict[str, Any] | None:
    answers = state.get("answers") or {}
    for key, prompt in COMMON:
        if key not in answers:
            return {"id": key, "prompt": prompt}
    stage = answers.get("life_stage")
    if stage == "high_school" and "under_18" not in answers:
        return {"id": "under_18", "prompt": "Are you under 18?"}
    for key, prompt in BRANCH.get(stage, BRANCH["experienced"]):
        if key not in answers:
            return {"id": key, "prompt": prompt}
    if "skills" not in answers:
        return {"id": "skills", "prompt": "List skills you want on the resume."}
    return None


def record_answer(state: dict[str, Any], question_id: str, answer: str) -> dict[str, Any]:
    answers = dict(state.get("answers") or {})
    answers[question_id] = (answer or "").strip()
    state = dict(state)
    state["answers"] = answers
    state["done"] = next_question(state) is None
    return state


def build_resume_from_answers(
    answers: dict[str, Any],
    full_name: str,
    email: str,
    provider=None,
) -> dict[str, Any]:
    """Build a resume using only facts present in the answers. Never invent employers, dates, degrees, or licenses."""
    blob = "\n".join(str(v) for v in answers.values())
    skills = [s.strip() for s in (answers.get("skills") or "").split(",") if s.strip()]
    experience = []
    roles = answers.get("roles") or answers.get("duties") or answers.get("activities") or answers.get("privileges") or ""
    if roles:
        experience.append(
            {
                "title": answers.get("life_stage", "Experience").replace("_", " "),
                "company": "",
                "dates": "",
                "bullets": [roles],
            }
        )
    education = []
    if answers.get("coursework"):
        education.append({"school": "", "degree": answers["coursework"], "dates": ""})
    licenses = []
    if answers.get("license"):
        licenses.append(answers["license"])
    if answers.get("certifications"):
        licenses.append(answers["certifications"])
    resume = {
        "full_name": full_name,
        "headline": answers.get("specialty") or answers.get("life_stage", "").replace("_", " "),
        "summary_html": f"<p>{_summary(blob, provider)}</p>",
        "location": answers.get("location") or "",
        "email": email,
        "phone": "",
        "website": "",
        "experience": experience,
        "education": education,
        "skills": skills,
        "metrics": [],
        "behavioral_qa": [],
        "licenses": licenses,
        "source_answers": answers,
    }
    resume["fabrication_flags"] = fabrication_flags(resume, answers)
    resume["llm_provider"] = getattr(provider, "name", "none")
    return resume


def _summary(blob: str, provider) -> str:
    fallback = blob[:800]
    if provider is None:
        return fallback
    try:
        raw = provider.complete(
            "Write a short resume summary using only these interview answers. Do not add employers, dates, degrees, or licenses.\n"
            + blob[:3000],
            system="Return plain text only.",
        )
    except Exception:
        return fallback
    text = (raw or "").strip()
    if not text or text.startswith("{"):
        return fallback
    return text[:800]


def fabrication_flags(resume: dict[str, Any], answers: dict[str, Any]) -> list[str]:
    blob = " ".join(str(v) for v in answers.values()).lower()
    flags = []
    for exp in resume.get("experience") or []:
        for field in ("company", "dates"):
            value = (exp.get(field) or "").strip()
            if value and value.lower() not in blob:
                flags.append(f"untraced {field}: {value}")
    for edu in resume.get("education") or []:
        school = (edu.get("school") or "").strip()
        if school and school.lower() not in blob:
            flags.append(f"untraced school: {school}")
    for lic in resume.get("licenses") or []:
        if lic and lic.lower() not in blob:
            flags.append(f"untraced license: {lic}")
    return flags

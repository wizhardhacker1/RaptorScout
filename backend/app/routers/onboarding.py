from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_current_user, require_csrf, require_mfa
from app.models import Resume, User
from app.llm.provider import provider_for_user
from app.schemas import OnboardingProfileIn, ResumeConfirmIn
from app.services.interview import build_resume_from_answers, next_question, record_answer
from app.services.resume_parse import (
    MAX_BYTES,
    ResumeParseError,
    education_from_text,
    parse_resume_isolated,
    profile_from_text,
    skills_from_text,
)
from app.services.taxonomy import keywords_for, load_taxonomy, search_occupations
from app.services.versions import create_version

router = APIRouter(tags=["onboarding"])


def _parse_in_worker(filename: str, data: bytes) -> str:
    return parse_resume_isolated(filename, data)


class AnswerIn(BaseModel):
    question_id: str
    answer: str


class TargetIn(BaseModel):
    codes: list[str] = []
    titles: list[str] = []
    job_types: list[str] = []


@router.get("/onboarding/interview")
def interview_state(user: User = Depends(get_current_user)):
    state = user.interview_state or {"answers": {}}
    return {"state": state, "question": next_question(state), "complete": next_question(state) is None}


@router.post("/onboarding/interview")
def answer_interview(
    payload: AnswerIn,
    user: User = Depends(require_mfa),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    state = record_answer(user.interview_state or {"answers": {}}, payload.question_id, payload.answer)
    user.interview_state = state
    if payload.question_id == "under_18":
        user.under_18 = payload.answer.strip().lower() in {"yes", "y", "true", "under 18"}
    db.commit()
    return {"state": state, "question": next_question(state), "complete": next_question(state) is None}


@router.post("/onboarding/interview/build")
def build_interview_resume(
    user: User = Depends(require_mfa),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    state = user.interview_state or {}
    if next_question(state) is not None:
        raise HTTPException(status_code=400, detail="Interview is not finished")
    built = build_resume_from_answers(
        state.get("answers") or {},
        user.full_name,
        user.email,
        provider_for_user(db, user.id),
    )
    resume = db.query(Resume).filter(Resume.user_id == user.id).one()
    resume.headline = built["headline"]
    resume.summary_html = built["summary_html"]
    resume.location = built["location"]
    resume.experience = built["experience"]
    resume.education = built["education"]
    resume.skills = built["skills"]
    create_version(db, user, resume, "Built from resume interview")
    db.commit()
    return built


@router.post("/onboarding/skip")
def skip_onboarding(
    user: User = Depends(require_mfa),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    user.onboarding_complete = True
    db.commit()
    return {"onboarding_complete": True, "skipped": True}


@router.post("/onboarding/resume-upload")
async def upload_resume(
    user: User = Depends(require_mfa),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
    file: UploadFile = File(...),
):
    data = await file.read(MAX_BYTES + 1)
    try:
        text = _parse_in_worker(file.filename or "resume.pdf", data)
    except ResumeParseError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    provider = provider_for_user(db, user.id)
    from app.services.ai_resume import parse_resume_profile, write_summary

    profile, parse_note = parse_resume_profile(text, provider)
    summary, summary_note = write_summary(profile, text, provider)
    profile["summary"] = summary
    draft = {
        "headline": profile.get("headline") or text.split(".", 1)[0][:120],
        "summary": summary,
        "skills": profile.get("skills") or [],
        "education": profile.get("education") or [],
        "location": profile.get("location") or "",
        "excerpt": text[:400],
        "provider": getattr(provider, "name", "none"),
        "ai_note": " ".join(note for note in (parse_note, summary_note) if note)[:300],
    }
    state = dict(user.interview_state or {})
    state["uploaded_resume_excerpt"] = text[:2000]
    state["resume_draft"] = draft
    user.interview_state = state
    resume = db.query(Resume).filter(Resume.user_id == user.id).one_or_none()
    if resume is None:
        resume = Resume(user_id=user.id)
        db.add(resume)
        db.flush()
    needs_choice = False
    if resume:
        resume.uploaded_text = text[:20000]
        resume.uploaded_profile = profile
        resume.ai_note = draft.get("ai_note") or ""
        from app.routers.resume import apply_uploaded_profile, builder_has_edits

        if builder_has_edits(resume):
            resume.pending_upload = resume.uploaded_profile
            needs_choice = True
        else:
            from app.services.profile_merge import apply_resume_parse

            apply_resume_parse(resume, resume.uploaded_profile)
            from app.services.versions import create_version
            from app.services.pipeline import refresh_unsubmitted_materials
            from app.services.skill_suggest import suggest_skills

            create_version(db, user, resume, "Filled builder from uploaded resume")
            resume.suggested_skills = suggest_skills(text, profile, provider)
            from app.services.candidate_graph import refresh_candidate

            refresh_candidate(db, user, provider, reparse=False)
            refresh_unsubmitted_materials(db, user)
    if needs_choice:
        from app.services.skill_suggest import suggest_skills

        resume.suggested_skills = suggest_skills(text, profile, provider)
    db.commit()
    return {
        "parsed": True,
        "chars": len(text),
        "excerpt": text[:400],
        "draft": draft,
        "worker": "parse_resume_upload",
        "needs_choice": needs_choice,
        "builder_updated": not needs_choice,
    }


@router.post("/onboarding/resume-confirm")
def confirm_resume(
    payload: ResumeConfirmIn,
    user: User = Depends(require_mfa),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    resume = db.query(Resume).filter(Resume.user_id == user.id).one()
    resume.headline = payload.headline
    safe_summary = payload.summary.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    resume.summary_html = f"<p>{safe_summary}</p>"
    resume.skills = payload.skills
    resume.location = payload.location
    if payload.education:
        resume.education = payload.education
    uploaded = resume.uploaded_profile or profile_from_text(resume.uploaded_text or "")
    if not resume.experience and uploaded.get("experience"):
        resume.experience = uploaded["experience"]
    if not resume.education and uploaded.get("education"):
        resume.education = uploaded["education"]
    if not resume.skills and uploaded.get("skills"):
        resume.skills = uploaded["skills"]
    if not resume.email and uploaded.get("email"):
        resume.email = str(uploaded["email"])[:320]
    if not resume.phone and uploaded.get("phone"):
        resume.phone = str(uploaded["phone"])[:40]
    create_version(db, user, resume, "Confirmed uploaded resume draft")
    db.commit()
    return {"confirmed": True, "headline": resume.headline}


@router.post("/onboarding/profile")
def save_onboarding_profile(
    payload: OnboardingProfileIn,
    user: User = Depends(require_mfa),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    selected = [item for item in (payload.fields or []) if item] or ([payload.field] if payload.field else [])
    if not selected:
        raise HTTPException(status_code=400, detail="Choose at least one career profile")
    from app.services.geocode import normalize_location

    home = normalize_location(payload.location)
    answers = {
        "life_stage": payload.experience_level,
        "location": home["label"] or payload.location or "remote",
        "work_authorization": "yes",
        "roles": payload.notes or f"{', '.join(selected)} ({payload.experience_level})",
        "skills": ", ".join(selected),
        "coursework": payload.education,
        "work_type": payload.work_type,
        "salary_band": payload.salary_band,
        "availability": payload.availability,
    }
    if payload.experience_level == "high_school":
        answers["under_18"] = "yes" if payload.under_18 else "no"
        user.under_18 = payload.under_18
    state = {"answers": answers, "profile": {**payload.model_dump(), "fields": selected}}
    user.interview_state = state
    prefs = user.preferences
    if prefs:
        prefs.radius_miles = payload.radius_miles
        prefs.job_types = [payload.work_type]
        prefs.career_profiles = selected
        prefs.work_settings = payload.work_settings or (["remote"] if not payload.location else ["remote", "hybrid", "on-site"])
        prefs.willing_to_relocate = payload.willing_to_relocate
        prefs.location_label = home["label"]
        prefs.location_city = home["city"]
        prefs.location_state = home["state"]
        prefs.location_zip = home["zip"]
        prefs.location_lat = home["lat"]
        prefs.location_lon = home["lon"]
        prefs.timezone = payload.timezone or home["timezone"]
        relocated = normalize_location(payload.relocate_to)
        prefs.relocate_to = relocated["label"] if payload.willing_to_relocate else ""
        if home["label"]:
            prefs.locations = [home["label"]]
            prefs.remote_only = prefs.work_settings == ["remote"]
    resume = db.query(Resume).filter(Resume.user_id == user.id).one()
    from app.services.profile_merge import filled
    from app.services.target_roles import normalize_roles, role_titles

    if prefs:
        roles = normalize_roles([{"title": item, "source": "user-entered"} for item in selected])
        prefs.target_roles = roles
        prefs.target_titles = role_titles(roles)
        if payload.salary_band and not prefs.min_pay:
            digits = "".join(ch for ch in payload.salary_band.split("-")[0] if ch.isdigit())
            prefs.min_pay = int(digits or 0)
            prefs.min_salary = prefs.min_pay
    built = {
        "headline": resume.headline,
        "summary_html": resume.summary_html,
        "location": resume.location or (home["label"] if home else ""),
        "experience": resume.experience or [],
        "education": resume.education or [],
        "skills": resume.skills or [],
    }
    if not filled(resume.location) and home.get("label"):
        resume.location = home["label"]
        built["location"] = resume.location
    if not filled(resume.experience):
        generated = build_resume_from_answers(answers, user.full_name, user.email, provider_for_user(db, user.id))
        resume.headline = resume.headline or generated["headline"]
        resume.summary_html = resume.summary_html or generated["summary_html"]
        resume.experience = generated["experience"]
        resume.education = resume.education or generated["education"]
        resume.skills = resume.skills or generated["skills"]
        built = generated
    create_version(db, user, resume, "Saved onboarding profile without replacing resume fields")
    db.commit()
    return {"complete": True, "resume": built}


@router.get("/onboarding/profile-suggestions")
def profile_suggestions(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from app.llm.provider import provider_for_user
    from app.services.career_profiles import suggest_profiles
    from app.services.tailor import resume_to_dict

    resume = db.query(Resume).filter(Resume.user_id == user.id).one_or_none()
    data = resume_to_dict(resume, user) if resume else {}
    if resume and resume.uploaded_profile:
        uploaded = resume.uploaded_profile
        for key in ("headline", "skills", "experience", "education", "certifications"):
            if not data.get(key) and uploaded.get(key):
                data[key] = uploaded[key]
        if uploaded.get("summary") and not data.get("summary_html"):
            data["summary"] = uploaded["summary"]
    return suggest_profiles(data, provider_for_user(db, user.id), data.get("behavioral_profile"))


@router.get("/onboarding/suggestions")
def career_suggestions(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    resume = db.query(Resume).filter(Resume.user_id == user.id).one_or_none()
    skills = " ".join((resume.skills if resume else []) or []).lower()
    headline = ((resume.headline if resume else "") or "").lower()
    answers = ((user.interview_state or {}).get("answers") or {})
    stage = answers.get("life_stage") or ""
    suggestions = []
    if stage == "high_school" or "lifeguard" in skills or "customer" in skills:
        suggestions.append({"title": "Cashiers", "seniority": "entry", "job_types": ["part-time", "seasonal"], "reason": "Entry-level customer roles match a first resume."})
        suggestions.append({"title": "Lifeguards, Ski Patrol, and Other Recreational Protective Service Workers", "seniority": "entry", "job_types": ["part-time", "seasonal"], "reason": "Aquatics or safety experience maps to lifeguard roles."})
    if "md" in headline or "physician" in headline or "internal medicine" in skills or stage == "licensed_clinical":
        suggestions.append({"title": "Physicians, Pathologists", "seniority": "licensed", "job_types": ["full-time", "per-diem"], "reason": "Clinical license and specialty answers point to physician roles."})
    if "python" in skills or "engineer" in headline:
        suggestions.append({"title": "Software Developers", "seniority": "senior" if "senior" in headline else "mid", "job_types": ["full-time", "remote"], "reason": "Resume skills include software engineering work."})
    if not suggestions:
        suggestions.append({"title": "General and Operations Managers", "seniority": "mid", "job_types": ["full-time"], "reason": "A broad operations search until more targeting detail is saved."})
    return {"suggestions": suggestions, "provider": "mock"}


@router.get("/taxonomy/search")
def taxonomy_search(q: str = "", user: User = Depends(get_current_user)):
    data = load_taxonomy()
    return {
        "version": data["version"],
        "attribution": data["attribution"],
        "results": search_occupations(q),
    }


@router.post("/onboarding/targets")
def save_targets(
    payload: TargetIn,
    user: User = Depends(require_mfa),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    titles = list(payload.titles)
    for code in payload.codes:
        titles.extend(keywords_for(code)[:2])
    prefs = user.preferences
    if prefs:
        prefs.target_titles = list(dict.fromkeys([t for t in titles if t]))
    state = dict(user.interview_state or {})
    state["targets"] = payload.model_dump()
    user.interview_state = state
    db.commit()
    return {"target_titles": prefs.target_titles if prefs else titles, "job_types": payload.job_types}

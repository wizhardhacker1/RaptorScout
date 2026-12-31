import base64

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_current_user, require_csrf
from app.models import Resume, User
from app.llm.provider import provider_for_user
from app.services.interview import build_resume_from_answers, next_question, record_answer
from app.services.resume_parse import ResumeParseError, parse_resume_bytes
from app.services.taxonomy import keywords_for, load_taxonomy, search_occupations
from app.services.versions import create_version

router = APIRouter(tags=["onboarding"])


def _parse_in_worker(filename: str, data: bytes) -> str:
    from app.config import get_settings

    if get_settings().testing:
        return parse_resume_bytes(filename, data)
    try:
        from app.workers.tasks import parse_resume_upload

        return parse_resume_upload.delay(filename, base64.b64encode(data).decode("ascii")).get(timeout=30)
    except Exception:
        return parse_resume_bytes(filename, data)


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
    user: User = Depends(get_current_user),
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
    user: User = Depends(get_current_user),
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
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    user.onboarding_complete = True
    db.commit()
    return {"onboarding_complete": True, "skipped": True}


@router.post("/onboarding/resume-upload")
async def upload_resume(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
    file: UploadFile = File(...),
):
    data = await file.read()
    try:
        text = _parse_in_worker(file.filename or "resume.pdf", data)
    except ResumeParseError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    state = dict(user.interview_state or {})
    state["uploaded_resume_excerpt"] = text[:2000]
    user.interview_state = state
    db.commit()
    return {"parsed": True, "chars": len(text), "excerpt": text[:400], "worker": "parse_resume_upload"}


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
    user: User = Depends(get_current_user),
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

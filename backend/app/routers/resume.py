from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_current_user, require_csrf, require_mfa
from app.models import Resume, ResumeVersion, User
from app.sanitize import sanitize_html, sanitize_text
from app.schemas import ResumeIn
from app.services.pdf import generate_resume_pdf
from app.services.tailor import resume_to_dict
from app.services.versions import create_version, referenced, version_diff

router = APIRouter(prefix="/resume", tags=["resume"])


def _serialize(resume: Resume) -> dict:
    return {
        "headline": resume.headline,
        "summary_html": resume.summary_html,
        "location": resume.location,
        "email": resume.email,
        "phone": resume.phone,
        "website": resume.website,
        "experience": resume.experience or [],
        "education": resume.education or [],
        "skills": resume.skills or [],
        "metrics": resume.metrics or [],
        "certifications": resume.certifications or [],
        "projects": resume.projects or [],
        "suggested_skills": resume.suggested_skills or [],
        "candidate_graph": resume.candidate_graph or {},
        "ai_note": resume.ai_note or "",
        "field_provenance": resume.field_provenance or {},
        "profile_suggestions": resume.profile_suggestions or {},
        "behavioral_qa": resume.behavioral_qa or [],
        "behavioral_profile": resume.behavioral_profile or {},
        "pending_upload": bool(resume.pending_upload),
        "current_version_id": resume.current_version_id,
    }


def _apply(resume: Resume, payload: ResumeIn) -> None:
    resume.headline = sanitize_text(payload.headline, 300)
    resume.summary_html = sanitize_html(payload.summary_html)
    resume.location = sanitize_text(payload.location, 200)
    resume.email = sanitize_text(payload.email, 320)
    resume.phone = sanitize_text(payload.phone, 40)
    resume.website = sanitize_text(payload.website, 300)
    resume.experience = payload.experience
    resume.education = payload.education
    resume.skills = [sanitize_text(s, 80) for s in payload.skills]
    resume.metrics = [sanitize_text(m, 300) for m in payload.metrics]
    resume.certifications = [sanitize_text(item, 160) for item in payload.certifications]
    resume.projects = payload.projects
    resume.suggested_skills = [sanitize_text(item, 80) for item in payload.suggested_skills]
    resume.behavioral_qa = payload.behavioral_qa
    if payload.behavioral_profile:
        resume.behavioral_profile = payload.behavioral_profile


@router.get("")
def get_resume(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    resume = db.query(Resume).filter(Resume.user_id == user.id).one_or_none()
    if not resume:
        raise HTTPException(status_code=404, detail="Resume not found")
    return _serialize(resume)


@router.put("")
def put_resume(
    payload: ResumeIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    resume = db.query(Resume).filter(Resume.user_id == user.id).one_or_none()
    if not resume:
        resume = Resume(user_id=user.id)
        db.add(resume)
        db.flush()
    _apply(resume, payload)
    provenance = dict(resume.field_provenance or {})
    for field in ("headline", "summary_html", "location", "email", "phone", "website", "experience", "education", "skills", "certifications", "projects"):
        provenance[field] = "user-entered"
    resume.field_provenance = provenance
    version = create_version(db, user, resume, payload.change_note or "Saved master resume")
    from app.llm.provider import provider_for_user
    from app.services.candidate_graph import refresh_candidate
    from app.services.pipeline import refresh_unsubmitted_materials

    refresh_candidate(db, user, provider_for_user(db, user.id), reparse=False)
    refresh_unsubmitted_materials(db, user)
    db.commit()
    body = _serialize(resume)
    body["version_number"] = version.version_number
    return body


@router.get("/versions")
def list_versions(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = (
        db.query(ResumeVersion)
        .filter(ResumeVersion.user_id == user.id)
        .order_by(ResumeVersion.version_number.desc())
        .all()
    )
    return [
        {
            "id": row.id,
            "version_number": row.version_number,
            "change_note": row.change_note,
            "archived": row.archived,
            "created_at": row.created_at.isoformat() if row.created_at else None,
            "referenced": referenced(db, row.id),
        }
        for row in rows
    ]


@router.get("/versions/{version_id}/diff")
def diff_version(version_id: str, against: str = "", user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    row = db.get(ResumeVersion, version_id)
    if not row or row.user_id != user.id:
        raise HTTPException(status_code=404, detail="Version not found")
    other = None
    if against:
        other = db.get(ResumeVersion, against)
    else:
        other = (
            db.query(ResumeVersion)
            .filter(ResumeVersion.user_id == user.id, ResumeVersion.version_number < row.version_number)
            .order_by(ResumeVersion.version_number.desc())
            .first()
        )
    if other and other.user_id != user.id:
        raise HTTPException(status_code=404, detail="Version not found")
    before = other.snapshot if other else {}
    return {"from": other.version_number if other else None, "to": row.version_number, "changes": version_diff(before, row.snapshot or {})}


@router.post("/versions/{version_id}/restore")
def restore_version(
    version_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    row = db.get(ResumeVersion, version_id)
    if not row or row.user_id != user.id:
        raise HTTPException(status_code=404, detail="Version not found")
    resume = db.query(Resume).filter(Resume.user_id == user.id).one()
    snap = row.snapshot or {}
    resume.headline = snap.get("headline") or ""
    resume.summary_html = snap.get("summary_html") or ""
    resume.location = snap.get("location") or ""
    resume.email = snap.get("email") or ""
    resume.phone = snap.get("phone") or ""
    resume.website = snap.get("website") or ""
    resume.experience = snap.get("experience") or []
    resume.education = snap.get("education") or []
    resume.skills = snap.get("skills") or []
    resume.metrics = snap.get("metrics") or []
    resume.certifications = snap.get("certifications") or []
    resume.behavioral_qa = snap.get("behavioral_qa") or []
    created = create_version(db, user, resume, f"Restored from version {row.version_number}")
    db.commit()
    return {"id": created.id, "version_number": created.version_number, "restored_from": row.version_number}


@router.delete("/versions/{version_id}")
def delete_version(
    version_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    row = db.get(ResumeVersion, version_id)
    if not row or row.user_id != user.id:
        raise HTTPException(status_code=404, detail="Version not found")
    if referenced(db, row.id):
        row.archived = True
        db.commit()
        return {"deleted": False, "archived": True, "reason": "version is referenced by applications"}
    db.delete(row)
    db.commit()
    return {"deleted": True, "archived": False}


def builder_has_edits(resume: Resume) -> bool:
    return bool(resume.headline or resume.summary_html or resume.experience or resume.skills or resume.education)


def apply_uploaded_profile(resume: Resume, profile: dict, mode: str) -> None:
    summary = sanitize_text(profile.get("summary") or "", 1200)
    if mode == "replace" or not resume.headline:
        resume.headline = sanitize_text(profile.get("headline") or resume.headline, 300)
    if mode == "replace" or not resume.summary_html:
        resume.summary_html = f"<p>{summary}</p>" if summary else resume.summary_html
    if mode == "replace" or not resume.experience:
        resume.experience = profile.get("experience") or resume.experience
    if mode == "replace" or not resume.education:
        resume.education = profile.get("education") or resume.education
    if mode == "replace" or not resume.skills:
        resume.skills = profile.get("skills") or resume.skills
    if mode == "replace" or not resume.certifications:
        resume.certifications = profile.get("certifications") or resume.certifications
    if mode == "replace" or not resume.projects:
        resume.projects = profile.get("projects") or resume.projects
    if profile.get("location") and (mode == "replace" or not resume.location):
        resume.location = sanitize_text(str(profile.get("location")), 200)
    if profile.get("website") and (mode == "replace" or not resume.website):
        resume.website = sanitize_text(str(profile.get("website")), 300)
    if (mode == "replace" or not resume.phone) and profile.get("phone"):
        resume.phone = sanitize_text(str(profile.get("phone")), 40)
    if mode == "merge":
        skills = list(resume.skills or [])
        for skill in profile.get("skills") or []:
            if skill not in skills:
                skills.append(skill)
        resume.skills = skills
        existing = {(item.get("company"), item.get("title"), item.get("dates")) for item in (resume.experience or [])}
        experience = list(resume.experience or [])
        for item in profile.get("experience") or []:
            key = (item.get("company"), item.get("title"), item.get("dates"))
            if key not in existing:
                experience.append(item)
        resume.experience = experience
    resume.pending_upload = {}


@router.post("/upload-choice")
def upload_choice(
    payload: dict,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    resume = db.query(Resume).filter(Resume.user_id == user.id).one()
    mode = payload.get("mode")
    if mode not in {"replace", "merge"}:
        raise HTTPException(status_code=400, detail="Choose replace or merge")
    profile = resume.pending_upload or resume.uploaded_profile or {}
    if not profile:
        raise HTTPException(status_code=400, detail="No uploaded resume is waiting")
    if mode == "replace":
        from app.services.profile_merge import apply_resume_parse

        apply_resume_parse(resume, profile)
        resume.pending_upload = {}
    else:
        apply_uploaded_profile(resume, profile, mode)
    create_version(db, user, resume, f"Applied uploaded resume ({mode})")
    from app.llm.provider import provider_for_user
    from app.services.pipeline import refresh_unsubmitted_materials
    from app.services.skill_suggest import suggest_skills

    resume.suggested_skills = suggest_skills(resume.uploaded_text or "", profile, provider_for_user(db, user.id))
    from app.services.candidate_graph import refresh_candidate

    refresh_candidate(db, user, provider_for_user(db, user.id), reparse=False)
    refresh_unsubmitted_materials(db, user)
    db.commit()
    return _serialize(resume)


@router.post("/improve")
def improve(
    user: User = Depends(require_mfa),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    from app.services.improve import improve_resume
    from app.services.tailor import resume_to_dict

    resume = db.query(Resume).filter(Resume.user_id == user.id).one()
    prefs = user.preferences
    roles = (prefs.target_titles if prefs else None) or []
    return improve_resume(db, user, resume_to_dict(resume, user), roles)


@router.post("/improve/apply")
def apply_improvement(
    payload: dict,
    user: User = Depends(require_mfa),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    resume = db.query(Resume).filter(Resume.user_id == user.id).one()
    accepted = payload.get("accepted") or []
    for item in accepted:
        original = sanitize_text(str(item.get("original") or ""), 500)
        proposed = sanitize_text(str(item.get("proposed") or ""), 500)
        if not original or not proposed or original == proposed:
            continue
        if item.get("section") == "summary" and original in (resume.summary_html or ""):
            resume.summary_html = (resume.summary_html or "").replace(original, proposed)
        if item.get("section") == "experience":
            experience = list(resume.experience or [])
            for role in experience:
                bullets = list(role.get("bullets") or [])
                role["bullets"] = [proposed if bullet == original else bullet for bullet in bullets]
            resume.experience = experience
    create_version(db, user, resume, "Accepted AI resume suggestions")
    db.commit()
    return _serialize(resume)


@router.get("/behavioral-bank")
def behavioral_bank(user: User = Depends(get_current_user)):
    from app.services.behavioral import assessment, bank_for

    answers = ((user.interview_state or {}).get("profile") or {})
    payload = assessment()
    payload["questions"] = bank_for(str(answers.get("experience_level") or ""))
    return payload


@router.post("/behavioral-assessment")
def save_assessment(
    payload: dict,
    user: User = Depends(require_mfa),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    from app.services.behavioral import score_assessment

    resume = db.query(Resume).filter(Resume.user_id == user.id).one()
    scored = score_assessment(payload.get("answers") or {})
    follow = sanitize_text(str(payload.get("follow_up") or ""), 500)
    if follow:
        scored["follow_up"] = follow
    resume.behavioral_profile = scored
    from app.services.candidate_graph import refresh_candidate

    refresh_candidate(db, user, None, reparse=False)
    db.commit()
    return scored


@router.get("/pdf")
def resume_pdf(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    resume = db.query(Resume).filter(Resume.user_id == user.id).one_or_none()
    if not resume:
        raise HTTPException(status_code=404, detail="Resume not found")
    pdf = generate_resume_pdf(resume_to_dict(resume, user))
    return Response(content=pdf, media_type="application/pdf")

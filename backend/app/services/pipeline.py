from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.models import Application, ApplicationEvent, Job, JobPreference, Resume, User
from app.services.apply import apply_to_job
from app.services.matching import score_job
from app.services.notify import notify_user
from app.services.pdf import generate_resume_pdf
from app.services.storage import object_key_for, put_pdf
from app.services.tailor import interview_prep_pack, resume_to_dict, tailor_resume
from app.sources.registry import all_sources


def _event(db: Session, app: Application, kind: str, detail: str) -> None:
    db.add(ApplicationEvent(application_id=app.id, user_id=app.user_id, kind=kind, detail=detail))


def prefs_dict(prefs: JobPreference | None) -> dict:
    if not prefs:
        return {
            "target_titles": [],
            "remote_only": True,
            "locations": [],
            "min_salary": 0,
            "company_blacklist": [],
            "match_threshold": 85,
            "daily_apply_cap": 10,
            "greenhouse_boards": [],
            "lever_companies": [],
            "ashby_boards": [],
            "auto_apply": False,
        }
    return {
        "target_titles": prefs.target_titles or [],
        "remote_only": prefs.remote_only,
        "locations": prefs.locations or [],
        "min_salary": prefs.min_salary,
        "company_blacklist": prefs.company_blacklist or [],
        "match_threshold": prefs.match_threshold,
        "daily_apply_cap": prefs.daily_apply_cap,
        "greenhouse_boards": prefs.greenhouse_boards or [],
        "lever_companies": prefs.lever_companies or [],
        "ashby_boards": prefs.ashby_boards or [],
        "auto_apply": prefs.auto_apply,
    }


def discover_for_user(db: Session, user: User) -> int:
    resume = user.resume or db.query(Resume).filter(Resume.user_id == user.id).one_or_none()
    prefs = user.preferences or db.query(JobPreference).filter(JobPreference.user_id == user.id).one_or_none()
    if not resume:
        return 0
    pref_data = prefs_dict(prefs)
    resume_data = resume_to_dict(resume, user)
    created = 0
    for source in all_sources():
        for discovered in source.fetch(pref_data):
            job = (
                db.query(Job)
                .filter(Job.source == discovered.source, Job.external_id == discovered.external_id)
                .one_or_none()
            )
            if not job:
                job = Job(
                    source=discovered.source,
                    external_id=discovered.external_id,
                    company=discovered.company,
                    title=discovered.title,
                    location=discovered.location,
                    remote=discovered.remote,
                    salary_min=discovered.salary_min,
                    salary_max=discovered.salary_max,
                    url=discovered.url,
                    apply_url=discovered.apply_url,
                    description=discovered.description,
                    raw=discovered.raw,
                )
                db.add(job)
                db.flush()
            existing = (
                db.query(Application)
                .filter(Application.user_id == user.id, Application.job_id == job.id)
                .one_or_none()
            )
            if existing:
                continue  # duplicate-application guard
            job_data = {
                "title": job.title,
                "company": job.company,
                "location": job.location,
                "remote": job.remote,
                "salary_min": job.salary_min,
                "salary_max": job.salary_max,
                "description": job.description,
                "source": job.source,
            }
            score, explanation = score_job(resume_data, pref_data, job_data)
            app = Application(
                user_id=user.id,
                job_id=job.id,
                status="queued",
                match_score=score,
                match_explanation=explanation,
            )
            db.add(app)
            db.flush()
            _event(db, app, "discovered", f"score={score}")
            created += 1
            if score >= int(pref_data["match_threshold"]):
                tailor_and_store(db, user, app, job, resume_data)
    db.commit()
    return created


def tailor_and_store(db: Session, user: User, app: Application, job: Job, resume_data: dict) -> None:
    job_data = {
        "title": job.title,
        "company": job.company,
        "description": job.description,
        "source": job.source,
        "apply_url": job.apply_url,
        "url": job.url,
    }
    tailored = tailor_resume(resume_data, job_data)
    pdf = generate_resume_pdf(tailored, job_data)
    key = object_key_for(user.id, app.id)
    try:
        put_pdf(key, pdf)
        app.pdf_object_key = key
    except Exception as exc:  # noqa: BLE001
        app.status = "action_required"
        app.action_reason = f"PDF storage failed: {exc}"
        _event(db, app, "pdf_error", str(exc))
        return
    app.tailored_resume = tailored
    app.interview_prep = interview_prep_pack(resume_data, job_data)
    _event(db, app, "tailored", key)
    if user.review_queue_enabled:
        app.status = "action_required"
        app.action_reason = "quality_review"
        app.quality_notes = "Review the tailored PDF before submit."
        notify_user(db, user, "Application ready for review", f"{job.title} at {job.company} is waiting in the review queue.")
    else:
        app.status = "queued"
        _event(db, app, "queued_for_apply", "review queue disabled")


def applications_today(db: Session, user_id: str) -> int:
    start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    return (
        db.query(Application)
        .filter(Application.user_id == user_id, Application.submitted_at.isnot(None), Application.submitted_at >= start)
        .count()
    )


def submit_application(db: Session, user: User, app: Application) -> Application:
    prefs = user.preferences or db.query(JobPreference).filter(JobPreference.user_id == user.id).one_or_none()
    cap = prefs.daily_apply_cap if prefs else 10
    if applications_today(db, user.id) >= cap:
        app.status = "action_required"
        app.action_reason = "daily_cap"
        _event(db, app, "daily_cap", f"cap={cap}")
        db.commit()
        return app
    if not user.mfa_enabled:
        app.status = "action_required"
        app.action_reason = "mfa_required"
        db.commit()
        return app
    job = app.job
    pdf = b""
    if app.pdf_object_key:
        from app.services.storage import get_pdf

        try:
            pdf = get_pdf(app.pdf_object_key)
        except Exception:
            pdf = b""
    result = apply_to_job(
        {
            "source": job.source,
            "apply_url": job.apply_url,
            "url": job.url,
            "title": job.title,
            "company": job.company,
        },
        pdf,
        {"full_name": user.full_name, "email": user.email, "phone": user.phone},
    )
    if result.status == "applied":
        app.status = "applied"
        app.submitted_at = datetime.now(timezone.utc)
        app.action_reason = ""
        _event(db, app, "applied", result.reason)
        notify_user(db, user, "Application submitted", f"Applied to {job.title} at {job.company}.")
    else:
        app.status = "action_required"
        app.action_reason = result.reason
        _event(db, app, "action_required", result.reason)
        notify_user(db, user, "Action required", f"{job.title}: {result.reason}")
    db.commit()
    db.refresh(app)
    return app


def process_queued_applies(db: Session) -> int:
    users = db.query(User).filter(User.auto_apply_enabled.is_(True), User.mfa_enabled.is_(True)).all()
    n = 0
    for user in users:
        prefs = user.preferences
        if not prefs or not prefs.auto_apply:
            continue
        queued = (
            db.query(Application)
            .filter(Application.user_id == user.id, Application.status == "queued", Application.pdf_object_key != "")
            .all()
        )
        for app in queued:
            submit_application(db, user, app)
            n += 1
    return n

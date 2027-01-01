from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.models import (
    Application,
    ApplicationEvent,
    Job,
    JobPreference,
    Resume,
    User,
    UserIntegration,
    WatchlistEntry,
)
from app.audit import audit
from app.services.apply import apply_to_job
from app.services.apply_alerts import emit_apply_alert
from app.services.dedupe import canonical_key
from app.services.health import record_source_run
from app.services.integrations import load_config
from app.services.matching import score_job_detailed
from app.services.minor_safe import minor_blocked
from app.services.billing import billing_blocks_apply
from app.services.trials import trial_blocks_apply
from app.services.notify import notify_user
from app.services.pdf import generate_resume_pdf
from app.services.review import decide_route, is_manual_source, pdf_hash, quality_checks
from app.services.storage import get_pdf, object_key_for, put_pdf
from app.services.tailor import interview_prep_pack, merge_resume_sources, tailor_resume
from app.services.versions import create_version
from app.sources.http import fixtures_enabled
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
        "min_pay": prefs.min_pay or prefs.min_salary,
        "pay_period": prefs.pay_period or "salary",
        "job_types": prefs.job_types or [],
        "career_profiles": prefs.career_profiles or [],
        "target_roles": prefs.target_roles or [],
        "location_label": prefs.location_label or "",
        "location_city": prefs.location_city or "",
        "location_state": prefs.location_state or "",
        "location_lat": prefs.location_lat,
        "location_lon": prefs.location_lon,
        "work_settings": prefs.work_settings or [],
        "willing_to_relocate": bool(prefs.willing_to_relocate),
        "relocate_to": prefs.relocate_to or "",
        "timezone": prefs.timezone or "",
        "radius_miles": prefs.radius_miles or 25,
    }


def discover_for_user(db: Session, user: User) -> int:
    resume = user.resume or db.query(Resume).filter(Resume.user_id == user.id).one_or_none()
    prefs = user.preferences or db.query(JobPreference).filter(JobPreference.user_id == user.id).one_or_none()
    if not resume:
        return 0
    pref_data = prefs_dict(prefs)
    watch = _watchlist_prefs(db, user.id)
    for key, values in watch.items():
        if values:
            pref_data[key] = list(dict.fromkeys([*(pref_data.get(key) or []), *values]))
    pref_data["keys"] = _user_keys(db, user.id)
    resume_data, _source = merge_resume_sources(resume, user)
    resume_data["behavioral_qa"] = resume.behavioral_qa or []
    if not resume.current_version_id:
        create_version(db, user, resume, "Initial master resume")
    created = 0
    seen_keys: set[str] = set()
    mode = "fixture" if fixtures_enabled() else "live"
    paused = set((prefs.paused_sources if prefs else None) or [])
    opted = {item.lower() for item in ((prefs.board_opt_out if prefs else None) or [])}
    from app.services.boards import board_block_reason, log_board_decision, policy_for

    for source in all_sources():
        source_name = getattr(source, "name", source.__class__.__name__)
        if source_name in paused or source_name.lower() in opted or policy_for(db, source_name).disabled:
            log_board_decision(db, user, source_name, "skip", "Board is paused, opted out, or disabled")
            continue
        found = 0
        error = ""
        try:
            from app.services.target_roles import search_queries

            queries = search_queries(pref_data)
            if fixtures_enabled() or len(queries) <= 1:
                discovered_jobs = source.fetch({**pref_data, "target_titles": queries or pref_data.get("target_titles") or []})
            else:
                discovered_jobs = []
                for query in queries:
                    discovered_jobs.extend(source.fetch({**pref_data, "target_titles": [query]}))
        except Exception as exc:  # noqa: BLE001
            discovered_jobs = []
            error = str(exc)
        for discovered in discovered_jobs:
            found += 1
            key = canonical_key(discovered.company, discovered.title, discovered.location, discovered.url)
            if key in seen_keys:
                continue
            seen_keys.add(key)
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
                    canonical_key=key,
                    attribution=str((discovered.raw or {}).get("attribution") or ""),
                )
                db.add(job)
                db.flush()
            from app.services.resolve import store_resolution

            store_resolution(job)
            existing = (
                db.query(Application)
                .filter(Application.user_id == user.id, Application.job_id == job.id)
                .one_or_none()
            )
            if existing:
                continue
            dup = (
                db.query(Application)
                .join(Job, Application.job_id == Job.id)
                .filter(Application.user_id == user.id, Job.canonical_key == key)
                .first()
            )
            if dup:
                continue
            job_data = {
                "title": job.title,
                "company": job.company,
                "location": job.location,
                "remote": job.remote,
                "salary_min": job.salary_min,
                "salary_max": job.salary_max,
                "description": job.description,
                "source": job.source,
                "url": job.url,
                "apply_url": job.apply_url,
            }
            blocked_minor = minor_blocked(job_data) if user.under_18 else ""
            board_reason = board_block_reason(db, user, job_data, applying=False)
            score, explanation, breakdown = score_job_detailed(resume_data, pref_data, job_data)
            if board_reason:
                breakdown = {**breakdown, "blocked": True, "skip_reason": board_reason, "score": 0}
                score = 0
                log_board_decision(db, user, job.source, "skip", board_reason)
            if blocked_minor:
                breakdown = {**breakdown, "blocked": True, "skip_reason": blocked_minor, "score": 0}
                score = 0
            app = Application(
                user_id=user.id,
                job_id=job.id,
                status="queued",
                match_score=score,
                match_explanation=explanation,
                match_breakdown=breakdown,
                skip_reason=breakdown.get("skip_reason") or "",
                master_version_id=resume.current_version_id or "",
            )
            db.add(app)
            db.flush()
            _event(db, app, "discovered", f"score={score}")
            created += 1
            if breakdown.get("blocked"):
                app.status = "rejected"
                app.action_reason = breakdown.get("skip_reason") or "blocked"
                continue
            tailor_and_store(db, user, app, job, resume_data)
        record_source_run(
            db,
            user_id=user.id,
            source=source.name,
            mode=mode if source.name != "fixture" else "fixture",
            jobs_found=found,
            error=error,
            key_configured=bool((pref_data.get("keys") or {}).get(source.name)),
        )
    db.commit()
    return created


def _watchlist_prefs(db: Session, user_id: str) -> dict:
    rows = db.query(WatchlistEntry).filter(WatchlistEntry.user_id == user_id).all()
    out = {
        "greenhouse_boards": [],
        "lever_companies": [],
        "ashby_boards": [],
        "smartrecruiters_boards": [],
    }
    mapping = {
        "greenhouse": "greenhouse_boards",
        "lever": "lever_companies",
        "ashby": "ashby_boards",
        "smartrecruiters": "smartrecruiters_boards",
    }
    for row in rows:
        key = mapping.get(row.source)
        if key:
            out[key].append(row.slug)
    return out


def _user_keys(db: Session, user_id: str) -> dict:
    rows = db.query(UserIntegration).filter(UserIntegration.user_id == user_id).all()
    return {row.provider: load_config(row) for row in rows}


def job_payload(job: Job) -> dict:
    return {
        "title": job.title,
        "company": job.company,
        "description": job.description,
        "source": job.source,
        "apply_url": job.resolved_apply_url or job.apply_url,
        "url": job.url,
        "resolved_apply_url": job.resolved_apply_url,
        "ats_type": job.ats_type,
        "needs_login": job.needs_login,
        "guest_apply": job.guest_apply,
    }


MATERIALS_VERSION = 5
UNSUBMITTED = {"queued", "action_required", "needs_login"}


def store_materials(db: Session, user: User, app: Application, job: Job, resume_data: dict) -> bool:
    """Write tailored materials and the PDF. Does not change application status."""
    job_data = job_payload(job)
    from app.llm.provider import provider_for_user
    from app.models import ResumeVersion

    tailored = tailor_resume(resume_data, job_data, provider_for_user(db, user.id))
    version_id = resume_data.get("master_version_id") or ""
    version_number = None
    if version_id:
        row = db.get(ResumeVersion, version_id)
        version_number = row.version_number if row else None
    tailored["materials_version"] = MATERIALS_VERSION
    tailored["master_version_id"] = version_id
    tailored["master_version_number"] = version_number
    tailored["generated_at"] = datetime.now(timezone.utc).isoformat()
    tailored["resume_source"] = resume_data.get("resume_source") or tailored.get("resume_source") or ""
    pdf = generate_resume_pdf(tailored, job_data)
    key = object_key_for(user.id, app.id)
    try:
        put_pdf(key, pdf)
        app.pdf_object_key = key
        app.pdf_sha256 = pdf_hash(pdf)
    except Exception as exc:  # noqa: BLE001
        app.status = "action_required"
        app.action_reason = f"PDF storage failed: {exc}"
        _event(db, app, "pdf_error", str(exc))
        return False
    app.tailored_resume = tailored
    app.cover_letter = tailored.get("cover_letter") or ""
    app.qa_answers = tailored.get("qa_answers") or resume_data.get("behavioral_qa") or []
    app.interview_prep = interview_prep_pack(resume_data, job_data)
    return True


def materials_are_stale(app: Application, resume: Resume | None) -> bool:
    if app.status not in UNSUBMITTED:
        return False
    data = app.tailored_resume or {}
    if data.get("materials_version") != MATERIALS_VERSION:
        return True
    current = (resume.current_version_id if resume else "") or ""
    return (data.get("master_version_id") or "") != current


def refresh_unsubmitted_materials(db: Session, user: User) -> int:
    resume = user.resume or db.query(Resume).filter(Resume.user_id == user.id).one_or_none()
    if not resume:
        return 0
    merged, _label = merge_resume_sources(resume, user)
    refreshed = 0
    rows = db.query(Application).filter(Application.user_id == user.id, Application.status.in_(tuple(UNSUBMITTED))).all()
    for app in rows:
        if store_materials(db, user, app, app.job, merged):
            refreshed += 1
    return refreshed


def tailor_and_store(db: Session, user: User, app: Application, job: Job, resume_data: dict) -> None:
    job_data = job_payload(job)
    if not store_materials(db, user, app, job, resume_data):
        return
    if job.needs_login:
        app.status = "needs_login"
        app.action_reason = "Needs login (extension coming)"
        _event(db, app, "needs_login", job.source)
        return
    tailored = app.tailored_resume or {}
    _event(db, app, "tailored", app.pdf_object_key or "")
    failures = quality_checks(resume_data, tailored, job_data)
    route, reason = decide_route(
        mode=user.review_mode or "auto",
        score=app.match_score,
        threshold=user.auto_submit_threshold or 85,
        review_floor=user.review_floor or 70,
        failures=failures,
        manual=is_manual_source(job_data),
    )
    if route == "auto":
        app.approved_pdf_sha256 = app.pdf_sha256
        app.approved_at = datetime.now(timezone.utc)
        app.quality_notes = reason
        app.status = "queued"
        app.master_version_id = resume_data.get("master_version_id") or app.master_version_id
        _event(db, app, "auto_approved", reason)
        audit(
            db,
            "auto_approve",
            reason,
            user.id,
            purpose="auto_approve",
            application_id=app.id,
            actor="system",
        )
        if user.mfa_enabled:
            submit_application(db, user, app, commit=False)
    elif route == "review":
        app.status = "action_required"
        app.action_reason = "quality_review"
        app.quality_notes = reason
        emit_apply_alert(
            db,
            user,
            "review_queue",
            job_title=job.title,
            company=job.company,
            score=app.match_score,
            reason=reason,
        )
    else:
        app.status = "queued"
        app.skip_reason = reason
        app.action_reason = reason
        _event(db, app, "held", reason)


def applications_today(db: Session, user_id: str) -> int:
    start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    return (
        db.query(Application)
        .filter(Application.user_id == user_id, Application.submitted_at.isnot(None), Application.submitted_at >= start)
        .count()
    )


def approve_application(db: Session, user: User, app: Application, *, reason: str = "user approved") -> Application:
    if not app.pdf_object_key:
        app.status = "action_required"
        app.action_reason = "missing pdf"
        return app
    pdf = get_pdf(app.pdf_object_key)
    digest = pdf_hash(pdf)
    app.pdf_sha256 = digest
    app.approved_pdf_sha256 = digest
    app.approved_at = datetime.now(timezone.utc)
    app.quality_notes = reason
    _event(db, app, "approved", reason)
    submitted = submit_application(db, user, app, commit=False)
    db.commit()
    db.refresh(submitted)
    return submitted


def submit_application(db: Session, user: User, app: Application, commit: bool = True) -> Application:
    prefs = user.preferences or db.query(JobPreference).filter(JobPreference.user_id == user.id).one_or_none()
    cap = prefs.daily_apply_cap if prefs else 10
    if applications_today(db, user.id) >= cap:
        app.status = "action_required"
        app.action_reason = "daily_cap"
        _event(db, app, "daily_cap", f"cap={cap}")
        if commit:
            db.commit()
        return app
    if trial_blocks_apply(user):
        app.status = "action_required"
        app.action_reason = "trial_expired"
        _event(db, app, "trial_expired", "Auto-apply is paused until billing is set up")
        if commit:
            db.commit()
        return app
    if billing_blocks_apply(db, user):
        app.status = "action_required"
        app.action_reason = "invoice_overdue"
        _event(db, app, "invoice_overdue", "Auto-apply is paused until the overdue invoice is paid")
        if commit:
            db.commit()
        return app
    if not user.mfa_enabled:
        app.status = "action_required"
        app.action_reason = "mfa_required"
        if commit:
            db.commit()
        return app
    job = app.job
    paused = set((prefs.paused_sources if prefs else None) or [])
    if job.source in paused:
        app.status = "action_required"
        app.action_reason = "source_paused"
        _event(db, app, "source_paused", job.source)
        if commit:
            db.commit()
        return app
    from app.services.boards import board_block_reason, log_board_decision

    board_reason = board_block_reason(
        db,
        user,
        {
            "source": job.ats_type or job.source,
            "company": job.company,
            "url": job.url,
            "apply_url": job.resolved_apply_url or job.apply_url,
            "ats_type": job.ats_type,
            "resolved_apply_url": job.resolved_apply_url,
            "guest_apply": job.guest_apply,
            "needs_login": job.needs_login,
        },
        applying=True,
    )
    if job.source and job.ats_type and job.source != job.ats_type:
        origin_reason = board_block_reason(
            db,
            user,
            {"source": job.source, "company": job.company, "url": job.url, "apply_url": job.url},
            applying=False,
        )
        if origin_reason:
            board_reason = origin_reason
    if board_reason:
        app.status = "action_required"
        app.action_reason = board_reason[:200]
        log_board_decision(db, user, job.source, "block", board_reason, app.id)
        _event(db, app, "board_block", board_reason)
        if commit:
            db.commit()
        return app
    pdf = b""
    if app.pdf_object_key:
        try:
            pdf = get_pdf(app.pdf_object_key)
        except Exception:
            pdf = b""
    digest = pdf_hash(pdf) if pdf else ""
    if not app.approved_pdf_sha256 or app.approved_pdf_sha256 != digest:
        app.status = "action_required"
        app.action_reason = "approval required for this PDF"
        _event(db, app, "approval_missing", digest)
        if commit:
            db.commit()
        return app
    if job.needs_login:
        app.status = "needs_login"
        app.action_reason = "Needs login (extension coming)"
        if commit:
            db.commit()
        return app
    apply_source = job.ats_type or job.source
    apply_url = job.resolved_apply_url or job.apply_url
    if is_manual_source(
        {
            "source": job.source,
            "url": job.url,
            "apply_url": apply_url,
            "ats_type": job.ats_type,
            "resolved_apply_url": job.resolved_apply_url,
            "guest_apply": job.guest_apply,
            "needs_login": job.needs_login,
        }
    ):
        app.status = "needs_login" if job.source in {"linkedin", "indeed", "monster", "glassdoor", "ziprecruiter", "bookmark"} else "action_required"
        app.action_reason = "Needs login (extension coming)" if app.status == "needs_login" else "manual source requires agent or user submit"
        if commit:
            db.commit()
        return app
    result = apply_to_job(
        {
            "source": apply_source,
            "apply_url": apply_url,
            "url": job.url,
            "title": job.title,
            "company": job.company,
            "guest_apply": job.guest_apply,
        },
        pdf,
        {"full_name": user.full_name, "email": user.email, "phone": user.phone},
    )
    if result.status == "applied":
        app.status = "applied"
        if user.trial_application_limit is not None:
            user.trial_applications_used = (user.trial_applications_used or 0) + 1
        app.submitted_at = datetime.now(timezone.utc)
        app.action_reason = ""
        _event(db, app, "applied", result.reason)
        audit(db, "submission", result.reason, user.id, purpose="submit", application_id=app.id, actor="worker")
        emit_apply_alert(
            db,
            user,
            "submit_success",
            job_title=job.title,
            company=job.company,
            score=app.match_score,
            materials_link=f"/api/applications/{app.id}/pdf/download",
        )
    else:
        app.status = "action_required"
        app.action_reason = result.reason
        _event(db, app, "action_required", result.reason)
        event = "submit_failure" if "fail" in (result.reason or "").lower() else "action_required"
        emit_apply_alert(
            db,
            user,
            event,
            job_title=job.title,
            company=job.company,
            score=app.match_score,
            reason=result.reason,
        )
    if commit:
        db.commit()
        db.refresh(app)
    return app


def process_queued_applies(db: Session) -> int:
    users = db.query(User).filter(User.auto_apply_enabled.is_(True), User.mfa_enabled.is_(True)).all()
    n = 0
    for user in users:
        if user.disabled or trial_blocks_apply(user) or billing_blocks_apply(db, user):
            continue
        prefs = user.preferences
        if not prefs or not prefs.auto_apply:
            continue
        queued = (
            db.query(Application)
            .filter(Application.user_id == user.id, Application.status == "queued", Application.pdf_object_key != "")
            .all()
        )
        for app in queued:
            if not app.approved_pdf_sha256:
                continue
            submit_application(db, user, app)
            n += 1
    return n

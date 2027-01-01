from __future__ import annotations

import base64
import email
import imaplib
from datetime import datetime, timezone

from app.db import SessionLocal
from app.models import Application, InboxMessage, JobPreference, Resume, User
from app.services.inbox import classify_email, extract_verification_links
from app.services.notify import notify_user, send_email
from app.services.pipeline import discover_for_user, process_queued_applies
from app.workers.celery_app import celery_app
from app.config import get_settings


def _db():
    return SessionLocal()


@celery_app.task(name="app.workers.tasks.parse_resume_upload")
def parse_resume_upload(filename: str, payload_b64: str) -> str:
    import base64

    from app.services.resume_parse import parse_resume_bytes

    return parse_resume_bytes(filename, base64.b64decode(payload_b64))


@celery_app.task(name="app.workers.tasks.flush_apply_alerts")
def flush_apply_alerts() -> int:
    from app.models import User
    from app.services.apply_alerts import flush_alerts

    db = _db()
    try:
        total = 0
        for user in db.query(User).all():
            total += flush_alerts(db, user)
        db.commit()
        return total
    finally:
        db.close()


@celery_app.task(name="app.workers.tasks.render_html_pdf_b64")
def render_html_pdf_b64(html: str) -> str:
    from app.services.pdf_chromium import render_pdf_chromium

    return base64.b64encode(render_pdf_chromium(html)).decode("ascii")


@celery_app.task(name="app.workers.tasks.check_board_health")
def check_board_health() -> int:
    from app.services.boards import check_all_boards

    db = _db()
    try:
        results = check_all_boards(db)
        db.commit()
        return len(results)
    finally:
        db.close()


@celery_app.task(name="app.workers.tasks.discover_user")
def discover_user(user_id: str) -> int:
    db = _db()
    try:
        user = db.get(User, user_id)
        if not user:
            return 0
        return discover_for_user(db, user)
    finally:
        db.close()


@celery_app.task(name="app.workers.tasks.discover_all_users")
def discover_all_users() -> int:
    db = _db()
    try:
        total = 0
        users = db.query(User).join(Resume, Resume.user_id == User.id).all()
        for user in users:
            total += discover_for_user(db, user)
        return total
    finally:
        db.close()


@celery_app.task(name="app.workers.tasks.process_applies")
def process_applies() -> int:
    db = _db()
    try:
        return process_queued_applies(db)
    finally:
        db.close()


@celery_app.task(name="app.workers.tasks.handle_inbox_message")
def handle_inbox_message(message_id: str) -> str:
    db = _db()
    try:
        msg = db.get(InboxMessage, message_id)
        if not msg:
            return "missing"
        settings = get_settings()
        from app.services.alerts import parse_alert_email
        from app.models import Job

        msg.classification = classify_email(msg.subject, msg.body)
        if msg.classification == "other" and (msg.auth_verified or (msg.dkim_pass and msg.spf_pass)):
            from app.services.resolve import store_resolution

            for alert in parse_alert_email(msg.sender, msg.subject, msg.body):
                job = Job(
                    source=alert["source"],
                    external_id=alert["canonical"] or alert["url"],
                    company=alert["company"],
                    title=alert["title"],
                    location=alert["location"],
                    url=alert["url"],
                    apply_url=alert["apply_url"],
                    description="",
                    canonical_key=alert["canonical"],
                )
                db.add(job)
                db.flush()
                store_resolution(job)
            if parse_alert_email(msg.sender, msg.subject, msg.body):
                msg.classification = "job_alert"
        user = None
        if msg.user_id:
            user = db.get(User, msg.user_id)
        elif msg.recipient:
            local = msg.recipient.split("@")[0]
            user = db.get(User, local)
            if user:
                msg.user_id = user.id
        if user and msg.classification == "verification":
            links = extract_verification_links(msg.body, settings.allowlisted_portal_domains)
            if links:
                notify_user(db, user, "Portal verification received", f"Allowlisted verification link captured ({len(links)}).")
            else:
                notify_user(db, user, "Verification email ignored", "No allowlisted portal links found.")
        if user and msg.classification in {"interview", "rejection", "offer", "viewed"}:
            apps = (
                db.query(Application)
                .filter(Application.user_id == user.id, Application.status.in_(["applied", "action_required", "interview", "viewed", "offer"]))
                .all()
            )
            target_status = {"interview": "interview", "rejection": "rejected", "offer": "offer", "viewed": "viewed"}[msg.classification]
            for app in apps:
                job = app.job
                hay = f"{msg.subject} {msg.body}".lower()
                if job.company.lower() in hay or job.title.lower() in hay:
                    from app.services.outcomes import InvalidTransition, record_status

                    try:
                        record_status(db, user, app, target_status, "alert email")
                    except InvalidTransition:
                        continue
                    break
        msg.processed = True
        db.commit()
        return msg.classification
    finally:
        db.close()


@celery_app.task(name="app.workers.tasks.poll_imap")
def poll_imap() -> int:
    settings = get_settings()
    if not settings.imap_host:
        return 0
    db = _db()
    count = 0
    try:
        client = imaplib.IMAP4_SSL(settings.imap_host, settings.imap_port) if settings.imap_ssl else imaplib.IMAP4(
            settings.imap_host, settings.imap_port
        )
        client.login(settings.imap_user, settings.imap_password)
        client.select("INBOX")
        _, data = client.search(None, "UNSEEN")
        for num in (data[0] or b"").split():
            _, msg_data = client.fetch(num, "(RFC822)")
            raw = msg_data[0][1]
            parsed = email.message_from_bytes(raw)
            body = ""
            if parsed.is_multipart():
                for part in parsed.walk():
                    if part.get_content_type() == "text/plain":
                        body = part.get_payload(decode=True).decode(errors="replace")
                        break
            else:
                payload = parsed.get_payload(decode=True)
                body = payload.decode(errors="replace") if payload else str(parsed.get_payload())
            rec = InboxMessage(
                recipient=parsed.get("To") or "",
                sender=parsed.get("From") or "",
                subject=parsed.get("Subject") or "",
                body=body,
            )
            db.add(rec)
            db.flush()
            handle_inbox_message(rec.id)
            count += 1
        client.logout()
        db.commit()
        return count
    except Exception:
        db.rollback()
        return count
    finally:
        db.close()


@celery_app.task(name="app.workers.tasks.send_daily_digests")
def send_daily_digests() -> int:
    db = _db()
    sent = 0
    try:
        users = db.query(User).all()
        for user in users:
            apps = db.query(Application).filter(Application.user_id == user.id).all()
            counts = {}
            for app in apps:
                counts[app.status] = counts.get(app.status, 0) + 1
            body = "Daily SierraX-RaptorScout digest\n" + "\n".join(f"{k}: {v}" for k, v in sorted(counts.items()))
            notify_user(db, user, "Daily digest", body, kind="digest")
            send_email(user.email, "SierraX-RaptorScout daily digest", body)
            sent += 1
        db.commit()
        return sent
    finally:
        db.close()

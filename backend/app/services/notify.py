from __future__ import annotations

import json
import logging
import smtplib
import time
from email.message import EmailMessage

import httpx
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Notification, OutboundWebhook, User
from app.security import hmac_sha256_hex
from app.ssrf import SSRFError, validate_public_url


def push_notification(db: Session, user_id: str, title: str, body: str, kind: str = "info") -> Notification:
    brand = get_settings().app_name
    branded = title if title.startswith(brand) else f"{brand}: {title}"
    note = Notification(user_id=user_id, title=branded, body=body, kind=kind)
    db.add(note)
    return note


def send_email(to_addr: str, subject: str, body: str) -> bool:
    settings = get_settings()
    if not settings.smtp_host:
        return False
    msg = EmailMessage()
    msg["From"] = settings.smtp_from
    msg["To"] = to_addr
    brand = settings.app_name
    msg["Subject"] = subject if subject.startswith(brand) else f"{brand}: {subject}"
    msg.set_content(body)
    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as smtp:
            if settings.smtp_starttls:
                smtp.starttls()
            if settings.smtp_user:
                smtp.login(settings.smtp_user, settings.smtp_password)
            smtp.send_message(msg)
        return True
    except Exception:
        return False


def send_sms(to_number: str, body: str) -> bool:
    settings = get_settings()
    if not (settings.twilio_account_sid and settings.twilio_auth_token and settings.twilio_from_number and to_number):
        return False
    url = (
        f"{settings.twilio_api_base.rstrip('/')}/2010-04-01/Accounts/"
        f"{settings.twilio_account_sid}/Messages.json"
    )
    try:
        validate_public_url(url)
        with httpx.Client(timeout=10.0) as client:
            resp = client.post(
                url,
                data={"From": settings.twilio_from_number, "To": to_number, "Body": body[:1400]},
                auth=(settings.twilio_account_sid, settings.twilio_auth_token),
            )
            return resp.status_code < 300
    except Exception:
        return False


def dispatch_outbound_webhooks(db: Session, user: User, event: str, payload: dict) -> None:
    settings = get_settings()
    hooks = db.query(OutboundWebhook).filter(OutboundWebhook.user_id == user.id, OutboundWebhook.enabled.is_(True)).all()
    body = json.dumps({"event": event, "payload": payload}, separators=(",", ":")).encode()
    ts = str(int(time.time()))
    signature = hmac_sha256_hex(settings.outbound_webhook_secret, ts.encode() + b"." + body)
    headers = {
        "Content-Type": "application/json",
        "X-RaptorScout-Timestamp": ts,
        "X-RaptorScout-Signature": f"sha256={signature}",
    }
    for hook in hooks:
        try:
            validate_public_url(hook.url, allowed_schemes=("https",))
        except SSRFError:
            continue
        try:
            with httpx.Client(timeout=8.0, follow_redirects=False) as client:
                client.post(hook.url, content=body, headers=headers)
        except Exception:
            logging.getLogger(__name__).exception("outbound webhook delivery failed")
            continue


def notify_user(db: Session, user: User, title: str, body: str, kind: str = "info") -> None:
    push_notification(db, user.id, title, body, kind)
    if user.notify_email:
        send_email(user.email, title, body)
    if user.notify_sms and user.phone:
        send_sms(user.phone, f"{title}: {body}")
    dispatch_outbound_webhooks(db, user, kind, {"title": title, "body": body})

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.crypto import current_key_version, decrypt_secret, encrypt_secret
from app.models import UserIntegration

SECRET_FIELDS = {
    "llm": ["api_key"],
    "adzuna": ["app_id", "app_key"],
    "jooble": ["api_key"],
    "careerjet": ["affiliate_id"],
    "usajobs": ["email", "api_key"],
    "muse": ["api_key"],
    "webhook": ["signing_secret"],
    "sms": ["account_sid", "auth_token"],
    "smtp": ["password"],
}

PUBLIC_FIELDS = {
    "llm": ["base_url", "model", "provider"],
    "webhook": ["url"],
    "sms": ["from_number"],
    "smtp": ["host", "port", "username", "from_addr", "security"],
    "usajobs": ["email"],
    "adzuna": ["app_id"],
}

REQUIRED_FIELDS = {
    "llm": ["api_key"],
    "adzuna": ["app_id", "app_key"],
    "jooble": ["api_key"],
    "careerjet": ["affiliate_id"],
    "usajobs": ["email", "api_key"],
    "muse": [],
    "webhook": ["url"],
    "sms": ["account_sid", "auth_token", "from_number"],
    "smtp": ["host", "port", "from_addr", "security"],
}


def missing_required(provider: str, config: dict[str, Any]) -> list[str]:
    missing = []
    for field in REQUIRED_FIELDS.get(provider, []):
        if config.get(field) in (None, ""):
            missing.append(field)
    if provider == "smtp" and str(config.get("security") or "") not in {"starttls", "ssl", "none"}:
        missing.append("security")
    if provider == "llm":
        chosen = str(config.get("provider") or "xai")
        if chosen not in {"xai", "openai", "anthropic", "openai_compat"}:
            missing.append("provider")
        if chosen == "openai_compat" and not config.get("base_url"):
            missing.append("base_url")
    return missing


def last4(value: str) -> str:
    text = (value or "").strip()
    return text[-4:] if text else ""


def save_integration(db: Session, user_id: str, provider: str, config: dict[str, Any]) -> UserIntegration:
    row = (
        db.query(UserIntegration)
        .filter(UserIntegration.user_id == user_id, UserIntegration.provider == provider)
        .one_or_none()
    )
    credential_value = "".join(())
    for field in SECRET_FIELDS.get(provider, []):
        if config.get(field):
            credential_value = str(config.get(field))
    public = {k: config.get(k) for k in PUBLIC_FIELDS.get(provider, []) if config.get(k) not in (None, "")}
    encrypted = encrypt_secret(json.dumps(config))
    now = datetime.now(timezone.utc)
    if row:
        row.config_encrypted = encrypted
        row.public_meta = public
        row.last4 = last4(credential_value)
        row.key_version = current_key_version()
        row.status = "connected"
        row.rotated_at = now
        row.last_error = ""
    else:
        row = UserIntegration(
            user_id=user_id,
            provider=provider,
            config_encrypted=encrypted,
            public_meta=public,
            last4=last4(credential_value),
            key_version=current_key_version(),
            status="connected",
        )
        db.add(row)
    db.flush()
    return row


def load_config(row: UserIntegration | None) -> dict[str, Any]:
    if not row or not row.config_encrypted:
        return {}
    return json.loads(decrypt_secret(row.config_encrypted))


def public_view(row: UserIntegration) -> dict[str, Any]:
    return {
        "id": row.id,
        "provider": row.provider,
        "last4": row.last4,
        "status": row.status,
        "public_meta": row.public_meta or {},
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "last_used_at": row.last_success_at.isoformat() if row.last_success_at else None,
        "last_test_at": row.last_test_at.isoformat() if row.last_test_at else None,
        "rotated_at": row.rotated_at.isoformat() if row.rotated_at else None,
        "key_version": row.key_version,
        "last_error": row.last_error,
    }

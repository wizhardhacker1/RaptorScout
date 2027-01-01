from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.audit import audit
from app.db import get_db
from app.deps import client_ip, get_current_user, require_csrf, require_mfa
from app.models import AgentToken, SourceHealth, User, UserIntegration, WatchlistEntry
from app.schemas import SourcePauseIn
from app.services.integrations import load_config, missing_required, public_view, save_integration
from app.config import get_settings
from app.sources.http import PROVIDER_HOSTS, assert_allowed, fixtures_enabled


def get_settings_force_mock() -> bool:
    settings = get_settings()
    return bool(settings.llm_force_mock or settings.testing)

router = APIRouter(tags=["integrations"])

PROVIDERS = {"llm", "adzuna", "jooble", "careerjet", "usajobs", "muse", "webhook", "sms", "smtp"}
WATCH_SOURCES = {"greenhouse", "lever", "ashby", "smartrecruiters"}


class IntegrationIn(BaseModel):
    config: dict = Field(default_factory=dict)


class WatchIn(BaseModel):
    source: str
    slug: str


class AgentTokenIn(BaseModel):
    name: str = "agent"
    scopes: list[str] = ["applications:read", "applications:write"]
    expires_days: int = 30


def _slug_ok(slug: str) -> bool:
    return bool(slug) and "/" not in slug and ".." not in slug and " " not in slug and len(slug) < 80


@router.get("/integrations")
def list_integrations(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(UserIntegration).filter(UserIntegration.user_id == user.id).all()
    return [public_view(r) for r in rows]


@router.put("/integrations/{provider}")
def put_integration(
    provider: str,
    payload: IntegrationIn,
    request: Request,
    user: User = Depends(require_mfa),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    if provider not in PROVIDERS:
        raise HTTPException(status_code=400, detail="Unknown provider")
    config = dict(payload.config or {})
    existing = (
        db.query(UserIntegration)
        .filter(UserIntegration.user_id == user.id, UserIntegration.provider == provider)
        .one_or_none()
    )
    if existing:
        previous = load_config(existing)
        for field, value in previous.items():
            if config.get(field) in (None, ""):
                config[field] = value
    if provider == "llm":
        config["provider"] = str(config.get("provider") or "xai")
        from app.llm.provider import resolve_llm_config

        _chosen, base, model, _key = resolve_llm_config(config)
        config["base_url"] = config.get("base_url") or base
        config["model"] = config.get("model") or model
    missing = missing_required(provider, config)
    if missing:
        raise HTTPException(status_code=400, detail="Missing required fields: " + ", ".join(missing))
    if provider == "webhook":
        from app.ssrf import SSRFError, validate_public_url

        try:
            validate_public_url(str(config.get("url") or ""), allowed_schemes=("https",))
        except SSRFError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        config["signing_secret"] = config.get("signing_secret") or secrets.token_urlsafe(24)
    if provider == "llm":
        from app.llm.provider import resolve_llm_config
        from app.ssrf import SSRFError, validate_public_url

        config["provider"] = str(config.get("provider") or "xai")
        _provider, base, model, _key = resolve_llm_config(config)
        if config["provider"] != "openai_compat":
            base = resolve_llm_config({"provider": config["provider"]})[1]
        config["base_url"] = base
        config["model"] = model
        if config["provider"] == "openai_compat":
            try:
                validate_public_url(base, allowed_schemes=("https",))
            except SSRFError as exc:
                raise HTTPException(status_code=400, detail="AI endpoint must be a public HTTPS URL") from exc
    row = save_integration(db, user.id, provider, config)
    audit(db, "key_rotate" if row.rotated_at else "key_create", provider, user.id, client_ip(request), purpose="integration", credential_id=row.id, actor="user")
    db.commit()
    body = public_view(row)
    if provider == "webhook":
        body["signing_secret_once"] = config["signing_secret"]
    return body


_TEST_HITS: dict[str, list[float]] = {}


def _limit_tests(user_id: str) -> None:
    import time

    now = time.time()
    hits = [stamp for stamp in _TEST_HITS.get(user_id, []) if now - stamp < 600]
    if len(hits) >= 8:
        _TEST_HITS[user_id] = hits
        raise HTTPException(status_code=429, detail="Too many connection tests. Try again later.")
    hits.append(now)
    _TEST_HITS[user_id] = hits


def probe_llm(config: dict) -> str:
    """One model-list request with the saved key. Does not send a completion."""
    from urllib.parse import urlparse

    from app.llm.provider import PROVIDER_DEFAULTS, resolve_llm_config
    from app.ssrf import SSRFError, validate_public_url

    chosen, base, _model, api_key = resolve_llm_config(config)
    if not api_key:
        raise HTTPException(status_code=400, detail="No AI key is saved.")
    if chosen != "openai_compat":
        base = PROVIDER_DEFAULTS[chosen]["base_url"]
    if not str(base).startswith("https://"):
        raise HTTPException(status_code=400, detail="AI endpoint must be a public HTTPS URL")
    host = (urlparse(base).hostname or "").lower()
    allowed = {"xai": "api.x.ai", "openai": "api.openai.com", "anthropic": "api.anthropic.com"}
    if chosen in allowed and host != allowed[chosen]:
        raise HTTPException(status_code=400, detail="AI endpoint host is not the selected provider")
    try:
        validate_public_url(base, allowed_schemes=("https",))
    except SSRFError as exc:
        raise HTTPException(status_code=400, detail="The AI endpoint is not a public HTTPS address") from exc
    import httpx

    if chosen == "anthropic":
        headers = {"x-api-key": api_key, "anthropic-version": "2023-06-01"}
        url = base.rstrip("/") + "/v1/models"
    else:
        headers = {"Authorization": f"Bearer {api_key}"}
        url = base.rstrip("/") + "/models"
    try:
        with httpx.Client(timeout=15.0, follow_redirects=False) as client:
            response = client.get(url, headers=headers)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail="The AI provider did not respond") from exc
    if response.status_code in {401, 403}:
        raise HTTPException(status_code=400, detail="The AI provider rejected the saved key")
    if response.status_code >= 400:
        raise HTTPException(status_code=400, detail=f"The AI provider rejected the model list request (HTTP {response.status_code})")
    return "Model list request succeeded. No completion tokens were used."


@router.post("/integrations/{provider}/test")
def test_integration(
    provider: str,
    request: Request,
    user: User = Depends(require_mfa),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    _limit_tests(user.id)
    row = (
        db.query(UserIntegration)
        .filter(UserIntegration.user_id == user.id, UserIntegration.provider == provider)
        .one_or_none()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Not configured")
    row.last_test_at = datetime.now(timezone.utc)
    if provider != "llm" and fixtures_enabled():
        row.status = "connected"
        row.last_success_at = row.last_test_at
        row.last_error = ""
        audit(db, "integration_test", f"{provider}:fixture", user.id, client_ip(request))
        db.commit()
        return {"ok": True, "mode": "fixture", "provider": provider, "detail": "Test used the mock provider and did not spend tokens."}
    if provider == "llm" and get_settings_force_mock():
        row.status = "connected"
        row.last_success_at = row.last_test_at
        row.last_error = ""
        audit(db, "integration_test", "llm:fixture", user.id, client_ip(request))
        db.commit()
        return {"ok": True, "mode": "fixture", "provider": provider, "detail": "Connected. Test used the mock provider and did not spend tokens."}
    if provider == "smtp":
        import smtplib

        config = load_config(row)
        host = str(config.get("host") or "")
        port = int(config.get("port") or 587)
        security = str(config.get("security") or "starttls")
        try:
            if security == "ssl":
                client = smtplib.SMTP_SSL(host, port, timeout=10)
            else:
                client = smtplib.SMTP(host, port, timeout=10)
            with client:
                if security == "starttls":
                    client.starttls()
                if config.get("username"):
                    client.login(str(config.get("username")), str(config.get("password") or ""))
        except Exception as exc:  # noqa: BLE001
            row.status = "failing"
            row.last_error = "SMTP connection failed"
            db.commit()
            raise HTTPException(status_code=400, detail="SMTP connection failed") from exc
        row.status = "connected"
        row.last_success_at = row.last_test_at
        row.last_error = ""
        audit(db, "integration_test", provider, user.id, client_ip(request))
        db.commit()
        return {"ok": True, "mode": "live", "provider": provider}
    hosts = PROVIDER_HOSTS.get(provider) or []
    if provider == "llm":
        try:
            detail = probe_llm(load_config(row))
        except HTTPException as exc:
            row.status = "failing"
            row.last_error = str(exc.detail)[:300]
            db.commit()
            raise
        row.status = "connected"
        row.last_success_at = row.last_test_at
        row.last_error = ""
        audit(db, "integration_test", provider, user.id, client_ip(request))
        db.commit()
        return {"ok": True, "mode": "live", "provider": provider, "detail": detail}
    elif hosts:
        try:
            assert_allowed(f"https://{hosts[0]}/", hosts)
        except Exception as exc:  # noqa: BLE001
            row.status = "failing"
            row.last_error = str(exc)[:300]
            db.commit()
            raise HTTPException(status_code=400, detail="Provider host failed allow-list") from exc
    row.status = "connected"
    row.last_success_at = row.last_test_at
    audit(db, "integration_test", provider, user.id, client_ip(request))
    db.commit()
    return {"ok": True, "mode": "live", "provider": provider}


@router.post("/integrations/{provider}/rotate")
def rotate_integration(
    provider: str,
    payload: IntegrationIn,
    request: Request,
    user: User = Depends(require_mfa),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    return put_integration(provider, payload, request, user, db, _)


@router.delete("/integrations/{provider}")
def delete_integration(
    provider: str,
    request: Request,
    user: User = Depends(require_mfa),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    row = (
        db.query(UserIntegration)
        .filter(UserIntegration.user_id == user.id, UserIntegration.provider == provider)
        .one_or_none()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Not found")
    db.delete(row)
    audit(db, "key_delete", provider, user.id, client_ip(request), purpose="integration", credential_id=row.id, actor="user")
    db.commit()
    return {"deleted": True}


@router.get("/watchlist")
def list_watchlist(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(WatchlistEntry).filter(WatchlistEntry.user_id == user.id).all()
    return [{"id": r.id, "source": r.source, "slug": r.slug} for r in rows]


@router.post("/watchlist")
def add_watch(
    payload: WatchIn,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    if payload.source not in WATCH_SOURCES or not _slug_ok(payload.slug):
        raise HTTPException(status_code=400, detail="Invalid board slug")
    row = WatchlistEntry(user_id=user.id, source=payload.source, slug=payload.slug.strip())
    db.add(row)
    audit(db, "watchlist_add", f"{payload.source}:{payload.slug}", user.id, client_ip(request))
    db.commit()
    return {"id": row.id, "source": row.source, "slug": row.slug}


@router.delete("/watchlist/{entry_id}")
def delete_watch(
    entry_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    row = db.get(WatchlistEntry, entry_id)
    if not row or row.user_id != user.id:
        raise HTTPException(status_code=404, detail="Not found")
    db.delete(row)
    db.commit()
    return {"deleted": True}


@router.get("/agent-tokens")
def list_tokens(user: User = Depends(require_mfa), db: Session = Depends(get_db)):
    rows = db.query(AgentToken).filter(AgentToken.user_id == user.id).all()
    return [
        {
            "id": r.id,
            "name": r.name,
            "scopes": r.scopes,
            "expires_at": r.expires_at.isoformat() if r.expires_at else None,
            "revoked_at": r.revoked_at.isoformat() if r.revoked_at else None,
            "last_used_at": r.last_used_at.isoformat() if r.last_used_at else None,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]


@router.post("/agent-tokens")
def create_token(
    payload: AgentTokenIn,
    request: Request,
    user: User = Depends(require_mfa),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    from app.crypto import encrypt_secret

    secret = secrets.token_urlsafe(32)
    row = AgentToken(
        user_id=user.id,
        name=payload.name,
        token_hash=hashlib.sha256(secret.encode()).hexdigest(),
        secret_encrypted=encrypt_secret(secret),
        scopes=payload.scopes,
        expires_at=datetime.now(timezone.utc) + timedelta(days=max(1, min(payload.expires_days, 365))),
    )
    db.add(row)
    db.flush()
    audit(db, "agent_token_create", row.id, user.id, client_ip(request))
    db.commit()
    return {"id": row.id, "token": secret, "expires_at": row.expires_at.isoformat()}


@router.delete("/agent-tokens/{token_id}")
def revoke_token(
    token_id: str,
    request: Request,
    user: User = Depends(require_mfa),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    row = db.get(AgentToken, token_id)
    if not row or row.user_id != user.id:
        raise HTTPException(status_code=404, detail="Not found")
    row.revoked_at = datetime.now(timezone.utc)
    audit(db, "agent_token_revoke", token_id, user.id, client_ip(request))
    db.commit()
    return {"revoked": True}


@router.get("/sources/pauses")
def source_pauses(user: User = Depends(get_current_user)):
    prefs = user.preferences
    return {
        "paused_sources": (prefs.paused_sources if prefs else []) or [],
        "auto_apply": bool(prefs.auto_apply) if prefs else False,
    }


@router.post("/sources/pauses")
def set_source_pause(
    payload: SourcePauseIn,
    request: Request,
    user: User = Depends(require_mfa),
    db: Session = Depends(get_db),
    _: None = Depends(require_csrf),
):
    prefs = user.preferences
    if not prefs:
        raise HTTPException(status_code=404, detail="Preferences not found")
    paused = list(prefs.paused_sources or [])
    if payload.paused and payload.source not in paused:
        paused.append(payload.source)
    if not payload.paused:
        paused = [item for item in paused if item != payload.source]
    prefs.paused_sources = paused
    if payload.global_pause is not None:
        prefs.auto_apply = not payload.global_pause
        user.auto_apply_enabled = prefs.auto_apply
    audit(db, "source_pause" if payload.paused else "source_resume", payload.source, user.id, client_ip(request))
    db.commit()
    return {"paused_sources": prefs.paused_sources, "auto_apply": prefs.auto_apply}


@router.get("/sources/apply-log")
def source_apply_log(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from app.models import Application, AuditLog

    rows = (
        db.query(AuditLog)
        .filter(AuditLog.user_id == user.id, AuditLog.action.in_(["submission", "source_pause", "source_resume"]))
        .order_by(AuditLog.created_at.desc())
        .limit(100)
        .all()
    )
    apps = {app.id: app for app in db.query(Application).filter(Application.user_id == user.id).all()}
    out = []
    for row in rows:
        app = apps.get(row.application_id) if row.application_id else None
        out.append(
            {
                "action": row.action,
                "detail": row.detail,
                "source": app.job.source if app else row.detail,
                "created_at": row.created_at.isoformat() if row.created_at else None,
                "row_hash": row.row_hash,
            }
        )
    return out


@router.get("/sources/health")
def source_health(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.query(SourceHealth)
    if user.role != "admin":
        q = q.filter(SourceHealth.user_id == user.id)
    rows = q.all()
    return [
        {
            "source": r.source,
            "mode": r.mode,
            "fixture": r.mode == "fixture",
            "last_run_at": r.last_run_at.isoformat() if r.last_run_at else None,
            "success_count": r.success_count,
            "error_count": r.error_count,
            "jobs_24h": r.jobs_24h,
            "jobs_7d": r.jobs_7d,
            "rate_limited": r.rate_limited,
            "last_error": r.last_error,
            "key_configured": r.key_configured,
            "consecutive_failures": r.consecutive_failures,
            "login_ok": r.login_ok,
            "selector_ok": r.selector_ok,
            "last_run_at": r.last_run_at.isoformat() if r.last_run_at else None,
            "user_id": r.user_id,
            "note": (
                "Greenhouse, Lever, and Ashby boards skew toward technology roles. Use Adzuna, Jooble, Careerjet, and USAJOBS for broader titles."
                if r.source in {"greenhouse", "lever", "ashby"}
                else ""
            ),
        }
        for r in rows
    ]

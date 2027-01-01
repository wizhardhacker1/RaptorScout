from functools import lru_cache
from typing import List

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "SierraX-RaptorScout"
    environment: str = "production"
    public_url: str = "https://localhost"
    proxy_domain: str = "inbox.raptorscout.local"

    database_url: str = "postgresql+psycopg://raptorscout:raptorscout@postgres:5432/raptorscout"
    redis_url: str = "redis://redis:6379/0"
    celery_broker_url: str = "redis://redis:6379/0"
    celery_result_backend: str = "redis://redis:6379/1"

    jwt_secret: str = Field(min_length=16)
    jwt_issuer: str = "raptorscout"
    session_cookie_name: str = "rs_session"
    csrf_cookie_name: str = "rs_csrf"
    cookie_secure: bool = True
    cookie_samesite: str = "lax"
    access_token_minutes: int = 30
    session_idle_minutes: int = 30
    session_absolute_hours: int = 12
    refresh_cookie_name: str = "rs_refresh"
    mfa_pending_minutes: int = 5
    login_max_failures: int = 5
    login_lockout_minutes: int = 15

    encryption_key_version: int = 1
    encryption_key_v1: str = ""
    encryption_key_v2: str = ""

    llm_provider: str = "mock"
    llm_api_key: str = ""
    llm_base_url: str = "https://api.x.ai/v1"
    llm_model: str = "grok-4-1-fast-non-reasoning"
    llm_force_mock: bool = True

    minio_endpoint: str = "minio:9000"
    minio_access_key: str = "raptorscout"
    minio_secret_key: str = "raptorscout"
    minio_bucket: str = "raptorscout-private"
    minio_use_ssl: bool = False
    presign_expires_seconds: int = 60

    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = "noreply@raptorscout.local"
    smtp_starttls: bool = True

    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    twilio_from_number: str = ""
    twilio_api_base: str = "https://api.twilio.com"

    inbox_webhook_secret: str = "dev-inbox-secret"
    inbox_allowlist_domains: str = (
        "greenhouse.io,lever.co,ashbyhq.com,boards.greenhouse.io,jobs.lever.co,jobs.ashbyhq.com"
    )

    imap_host: str = ""
    imap_port: int = 993
    imap_user: str = ""
    imap_password: str = ""
    imap_ssl: bool = True

    outbound_webhook_secret: str = "dev-outbound-secret"

    enable_fixture_source: bool = True
    fixture_jobs_path: str = "/fixtures/jobs.json"
    discovery_interval_minutes: int = 30
    default_match_threshold: int = 85
    default_review_floor: int = 70
    default_daily_apply_cap: int = 10
    default_auto_approve: bool = True
    per_domain_rate_limit_per_minute: int = 6

    cors_origins: str = ""
    admin_emails: str = ""
    github_repo: str = "wizhardhacker1/RaptorScout"
    app_version: str = "1.0.0"
    git_commit: str = "unknown"
    advisory_report_path: str = "/app/advisory-report.json"

    @field_validator("llm_force_mock", mode="before")
    @classmethod
    def _boolish(cls, v):
        if isinstance(v, str):
            return v.strip().lower() in {"1", "true", "yes", "on"}
        return v

    @property
    def allowlisted_portal_domains(self) -> List[str]:
        return [d.strip().lower() for d in self.inbox_allowlist_domains.split(",") if d.strip()]

    @property
    def testing(self) -> bool:
        return self.environment.lower() in {"test", "testing", "ci"}

    @property
    def admin_email_set(self) -> set[str]:
        return {e.strip().lower() for e in self.admin_emails.split(",") if e.strip()}


@lru_cache
def get_settings() -> Settings:
    return Settings()

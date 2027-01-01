from typing import Any

from pydantic import BaseModel, EmailStr, Field


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)
    full_name: str = Field(default="", max_length=200)


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class PasswordChangeIn(BaseModel):
    current_password: str
    new_password: str = Field(min_length=12, max_length=128)


class PasswordResetRequestIn(BaseModel):
    email: EmailStr


class PasswordResetConfirmIn(BaseModel):
    token: str = Field(min_length=16, max_length=200)
    new_password: str = Field(min_length=12, max_length=128)
    code: str = Field(min_length=6, max_length=32)


class RecoveryRegenIn(BaseModel):
    code: str = Field(min_length=6, max_length=32)


class StaffRoleIn(BaseModel):
    role: str = Field(pattern="^(user|support|admin)$")


class TrialIn(BaseModel):
    days: int | None = Field(default=None, ge=1, le=3650)
    applications: int | None = Field(default=None, ge=1, le=100000)


class BillingSettingsIn(BaseModel):
    fee_type: str = Field(pattern="^(flat|percent)$")
    fee_flat_cents: int | None = Field(default=None, ge=1, le=10_000_000)
    fee_percent: int | None = Field(default=None, ge=1, le=100)
    grace_days: int = Field(default=30, ge=1, le=365)
    installment_count: int | None = Field(default=None, ge=2, le=24)
    venmo_handle: str = Field(default="", max_length=40)
    zelle_destination: str = Field(default="", max_length=320)


class HiredIn(BaseModel):
    first_month_salary_cents: int | None = Field(default=None, ge=1, le=100_000_000)


class OnboardingProfileIn(BaseModel):
    field: str = Field(default="", max_length=120)
    fields: list[str] = []
    experience_level: str = Field(pattern="^(high_school|college|entry_level|experienced|career_changer|executive)$")
    education: str = Field(default="", max_length=200)
    work_type: str = Field(pattern="^(full-time|part-time|contract|internship)$")
    location: str = Field(default="", max_length=200)
    work_settings: list[str] = []
    willing_to_relocate: bool = False
    relocate_to: str = Field(default="", max_length=200)
    timezone: str = Field(default="", max_length=80)
    radius_miles: int = Field(default=25, ge=0, le=500)
    salary_band: str = Field(default="", max_length=40)
    availability: str = Field(default="", max_length=80)
    under_18: bool = False
    notes: str = Field(default="", max_length=2000)


class ResumeConfirmIn(BaseModel):
    headline: str = Field(default="", max_length=200)
    summary: str = Field(default="", max_length=2000)
    skills: list[str] = []
    location: str = Field(default="", max_length=200)
    education: list[dict] = []


class StatusUpdateIn(BaseModel):
    status: str = Field(pattern="^(applied|viewed|interview|offer|hired|rejected|withdrawn)$")
    first_month_salary_cents: int | None = Field(default=None, ge=1, le=100_000_000)


class SourcePauseIn(BaseModel):
    source: str = Field(min_length=1, max_length=40)
    paused: bool
    global_pause: bool | None = None


class PaymentClaimIn(BaseModel):
    reference: str = Field(default="", max_length=120)


class InvoiceActionIn(BaseModel):
    note: str = Field(default="", max_length=300)
    discount_cents: int | None = Field(default=None, ge=0, le=10_000_000)


class MFACodeIn(BaseModel):
    code: str = Field(min_length=6, max_length=16)


class RecoveryIn(BaseModel):
    code: str = Field(min_length=8, max_length=20)


class ResumeIn(BaseModel):
    headline: str = ""
    summary_html: str = ""
    location: str = ""
    email: str = ""
    phone: str = ""
    website: str = ""
    experience: list[dict[str, Any]] = []
    education: list[dict[str, Any]] = []
    skills: list[str] = []
    metrics: list[str] = []
    certifications: list[str] = []
    projects: list[dict[str, Any]] = []
    suggested_skills: list[str] = []
    behavioral_qa: list[dict[str, Any]] = []
    behavioral_profile: dict[str, Any] = {}
    change_note: str = ""


class PreferencesIn(BaseModel):
    target_titles: list[str] = []
    remote_only: bool = True
    locations: list[str] = []
    min_salary: int = 0
    company_blacklist: list[str] = []
    board_opt_out: list[str] = []
    match_threshold: int = Field(default=85, ge=0, le=100)
    daily_apply_cap: int = Field(default=10, ge=1, le=100)
    greenhouse_boards: list[str] = []
    lever_companies: list[str] = []
    ashby_boards: list[str] = []
    auto_apply: bool = False
    review_queue_enabled: bool = False
    review_mode: str = "auto"
    auto_submit_threshold: int = Field(default=85, ge=0, le=100)
    review_floor: int = Field(default=70, ge=0, le=100)
    min_pay: int = 0
    pay_period: str = "salary"
    schedule: str = ""
    job_types: list[str] = []
    career_profiles: list[str] = []
    location_query: str = ""
    work_settings: list[str] = []
    willing_to_relocate: bool = False
    relocate_to: str = ""
    timezone: str = ""
    radius_miles: int = 25


class CredentialIn(BaseModel):
    portal: str
    username: str = ""
    password: str


class ApiKeyIn(BaseModel):
    name: str
    secret: str


class WebhookIn(BaseModel):
    url: str


class InboxIn(BaseModel):
    recipient: str
    sender: str = ""
    subject: str = ""
    body: str = ""
    dkim_pass: bool = False
    spf_pass: bool = False


class ProfileIn(BaseModel):
    full_name: str = ""
    phone: str = ""
    notify_email: bool = True
    notify_sms: bool = False
    notify_prefs: dict[str, Any] = {}
    quiet_hours_start: str = ""
    quiet_hours_end: str = ""
    alert_batch_minutes: int = Field(default=15, ge=1, le=180)
    audit_retention_days: int = Field(default=365, ge=30, le=3650)

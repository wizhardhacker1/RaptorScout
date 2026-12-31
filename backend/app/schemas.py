from typing import Any

from pydantic import BaseModel, EmailStr, Field


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)
    full_name: str = Field(default="", max_length=200)


class LoginIn(BaseModel):
    email: EmailStr
    password: str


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
    behavioral_qa: list[dict[str, Any]] = []


class PreferencesIn(BaseModel):
    target_titles: list[str] = []
    remote_only: bool = True
    locations: list[str] = []
    min_salary: int = 0
    company_blacklist: list[str] = []
    match_threshold: int = Field(default=85, ge=0, le=100)
    daily_apply_cap: int = Field(default=10, ge=1, le=100)
    greenhouse_boards: list[str] = []
    lever_companies: list[str] = []
    ashby_boards: list[str] = []
    auto_apply: bool = False
    review_queue_enabled: bool = True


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


class ProfileIn(BaseModel):
    full_name: str = ""
    phone: str = ""
    notify_email: bool = True
    notify_sms: bool = False

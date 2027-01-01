"""Field-level profile merges. User-entered values always win."""

from __future__ import annotations

from typing import Any

SOURCES = ("resume-parsed", "ai-suggested", "user-entered")


def filled(value: Any) -> bool:
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, list):
        return any(filled(item) if not isinstance(item, dict) else any(filled(v) for v in item.values()) for item in value)
    if isinstance(value, dict):
        return any(filled(item) for item in value.values())
    return value not in (None, "", 0, False)


def mark(provenance: dict | None, field: str, source: str) -> dict:
    current = dict(provenance or {})
    if source in SOURCES:
        current[field] = source
    return current


def merge_value(current: Any, incoming: Any, current_source: str, incoming_source: str) -> tuple[Any, str, bool]:
    """Return value, source, and whether a suggestion should be offered instead of writing."""
    if not filled(incoming):
        return current, current_source, False
    if not filled(current):
        return incoming, incoming_source, False
    if current_source == "user-entered" and incoming_source != "user-entered":
        return current, current_source, incoming != current
    if incoming_source == "user-entered":
        return incoming, "user-entered", False
    if incoming_source == "resume-parsed" and current_source != "user-entered" and not filled(current):
        return incoming, incoming_source, False
    return current, current_source or incoming_source, incoming != current


def apply_resume_parse(resume, profile: dict[str, Any]) -> dict[str, Any]:
    """Fill empty resume fields from a parse. Never overwrite a filled field."""
    provenance = dict(resume.field_provenance or {})
    suggestions: dict[str, Any] = dict(resume.profile_suggestions or {})
    mapping = {
        "headline": profile.get("headline") or "",
        "summary_html": f"<p>{profile.get('summary')}</p>" if profile.get("summary") else "",
        "location": profile.get("location") or "",
        "email": profile.get("email") or "",
        "phone": profile.get("phone") or "",
        "website": profile.get("website") or "",
        "experience": profile.get("experience") or [],
        "education": profile.get("education") or [],
        "skills": profile.get("skills") or [],
        "certifications": profile.get("certifications") or [],
        "projects": profile.get("projects") or [],
    }
    for field, incoming in mapping.items():
        current = getattr(resume, field)
        value, source, suggest = merge_value(current, incoming, provenance.get(field) or "", "resume-parsed")
        if suggest:
            suggestions[field] = incoming
            continue
        if value != current:
            setattr(resume, field, value)
            provenance[field] = source
    resume.field_provenance = provenance
    resume.profile_suggestions = suggestions
    return suggestions

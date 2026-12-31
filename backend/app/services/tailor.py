from __future__ import annotations

import json
from typing import Any

from app.llm.provider import get_llm_provider
from app.sanitize import sanitize_html, sanitize_text


def resume_to_dict(resume, user) -> dict[str, Any]:
    return {
        "full_name": user.full_name,
        "headline": resume.headline,
        "summary_html": resume.summary_html,
        "location": resume.location,
        "email": resume.email or user.email,
        "phone": resume.phone or user.phone,
        "website": resume.website,
        "experience": resume.experience or [],
        "education": resume.education or [],
        "skills": resume.skills or [],
        "metrics": resume.metrics or [],
        "behavioral_qa": resume.behavioral_qa or [],
        "master_version_id": getattr(resume, "current_version_id", "") or "",
    }


def tailor_resume(resume: dict[str, Any], job: dict[str, Any]) -> dict[str, Any]:
    provider = get_llm_provider()
    prompt = (
        "Tailor this resume to the job. Return JSON with summary and highlighted_skills.\n"
        f"JOB: {job.get('title')} at {job.get('company')}\n"
        f"DESCRIPTION: {(job.get('description') or '')[:4000]}\n"
        f"RESUME_SKILLS: {resume.get('skills')}\n"
        f"HEADLINE: {resume.get('headline')}"
    )
    raw = provider.complete(prompt, system="Return compact JSON only.")
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        parsed = {"summary": raw[:500], "highlighted_skills": resume.get("skills") or []}

    tailored = dict(resume)
    summary = parsed.get("summary") or resume.get("summary_html") or ""
    tailored["summary_html"] = sanitize_html(f"<p>{sanitize_text(summary, 1200)}</p>")
    highlighted = parsed.get("highlighted_skills") or []
    skills = list(resume.get("skills") or [])
    # Promote overlapping skills to the front for ATS keyword matching.
    job_text = f"{job.get('title', '')} {job.get('description', '')}".lower()
    skills_sorted = sorted(skills, key=lambda s: (0 if s.lower() in job_text else 1, s.lower()))
    for skill in highlighted:
        if skill not in skills_sorted:
            skills_sorted.append(skill)
    tailored["skills"] = skills_sorted
    tailored["target_job"] = {"title": job.get("title"), "company": job.get("company")}
    tailored["cover_letter"] = (
        f"I am applying for {job.get('title')} at {job.get('company')}. "
        f"{sanitize_text(summary, 400)}"
    )
    tailored["qa_answers"] = resume.get("behavioral_qa") or []
    return tailored


def interview_prep_pack(resume: dict[str, Any], job: dict[str, Any]) -> dict[str, Any]:
    provider = get_llm_provider()
    prompt = (
        "Create an interview prep pack as JSON with questions and talking_points.\n"
        f"JOB: {job.get('title')} at {job.get('company')}\n"
        f"RESUME: {resume.get('headline')} skills={resume.get('skills')}"
    )
    raw = provider.complete(prompt)
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        parsed = {"questions": [raw[:300]], "talking_points": []}
    qa = resume.get("behavioral_qa") or []
    parsed["behavioral_qa"] = qa
    return parsed

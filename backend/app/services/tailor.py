from __future__ import annotations

import json
from typing import Any

from app.llm.provider import get_llm_provider, provider_for_user
from app.sanitize import sanitize_html, sanitize_text
from app.services.resume_parse import profile_from_text


def resume_to_dict(resume, user) -> dict[str, Any]:
    return {
        "full_name": user.full_name,
        "headline": resume.headline,
        "summary_html": resume.summary_html,
        "location": resume.location,
        "email": user.email,
        "phone": resume.phone or user.phone,
        "website": resume.website,
        "experience": resume.experience or [],
        "education": resume.education or [],
        "skills": resume.skills or [],
        "metrics": resume.metrics or [],
        "certifications": getattr(resume, "certifications", None) or [],
        "projects": getattr(resume, "projects", None) or [],
        "behavioral_qa": resume.behavioral_qa or [],
        "behavioral_profile": getattr(resume, "behavioral_profile", None) or {},
        "ai_note": getattr(resume, "ai_note", "") or "",
        "master_version_id": getattr(resume, "current_version_id", "") or "",
        "candidate_graph": getattr(resume, "candidate_graph", None) or {},
        "suggested_skills": getattr(resume, "suggested_skills", None) or [],
    }


def _filled(value: Any) -> bool:
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, list):
        return any(_filled(item) if not isinstance(item, dict) else any(_filled(v) for v in item.values()) for item in value)
    return bool(value)


def uploaded_profile_for(resume, user) -> dict[str, Any]:
    stored = getattr(resume, "uploaded_profile", None) or {}
    text = getattr(resume, "uploaded_text", "") or ""
    if not text:
        text = str(((user.interview_state or {}).get("uploaded_resume_excerpt") or ""))
    if stored:
        return stored
    if text:
        return profile_from_text(text)
    return {}


def merge_resume_sources(resume, user) -> tuple[dict[str, Any], str]:
    """Builder fields win when present. Uploaded facts fill the gaps. Nothing is invented."""
    builder = resume_to_dict(resume, user)
    uploaded = uploaded_profile_for(resume, user)
    has_upload = bool(uploaded) or bool(getattr(resume, "uploaded_text", "") or "")
    has_builder = any(
        _filled(builder.get(key))
        for key in ("headline", "summary_html", "experience", "education", "skills")
    )
    merged = dict(builder)
    merged["full_name"] = user.full_name
    merged["email"] = user.email
    if uploaded:
        if not _filled(merged.get("headline")) and uploaded.get("headline"):
            merged["headline"] = uploaded["headline"]
        if not _filled(merged.get("summary_html")) and uploaded.get("summary"):
            merged["summary_html"] = sanitize_html(f"<p>{sanitize_text(uploaded['summary'], 1200)}</p>")
        if not _filled(merged.get("experience")) and uploaded.get("experience"):
            merged["experience"] = uploaded["experience"]
        if not _filled(merged.get("education")) and uploaded.get("education"):
            merged["education"] = uploaded["education"]
        if not _filled(merged.get("skills")) and uploaded.get("skills"):
            merged["skills"] = uploaded["skills"]
        if not _filled(merged.get("projects")) and uploaded.get("projects"):
            merged["projects"] = uploaded["projects"]
        if not _filled(merged.get("certifications")) and uploaded.get("certifications"):
            merged["certifications"] = uploaded["certifications"]
        if not _filled(merged.get("phone")) and uploaded.get("phone"):
            merged["phone"] = uploaded["phone"]
        if not _filled(merged.get("location")) and uploaded.get("location"):
            merged["location"] = uploaded["location"]
    if has_upload and has_builder:
        label = "Uploaded resume with resume-builder edits. Builder edits were kept."
    elif has_upload:
        label = "Uploaded resume"
    else:
        label = "Resume builder"
    merged["resume_source"] = label
    return merged, label


def _plain(html: str) -> str:
    return sanitize_text(re_sub_tags(html), 1200)


def re_sub_tags(html: str) -> str:
    import re

    return re.sub(r"<[^>]+>", " ", html or "")


def _job_text(job: dict[str, Any]) -> str:
    return f"{job.get('title', '')} {job.get('description', '')}".lower()


def _overlap(text: str, job_text: str) -> int:
    words = {part for part in re_words(text) if len(part) > 2}
    return sum(1 for word in words if word in job_text)


def re_words(text: str) -> list[str]:
    import re

    return re.findall(r"[a-z0-9+#.]+", (text or "").lower())


def tailor_resume(resume: dict[str, Any], job: dict[str, Any], provider=None) -> dict[str, Any]:
    job_text = _job_text(job)
    skills = [str(skill) for skill in (resume.get("skills") or []) if str(skill).strip()]
    skills_sorted = sorted(skills, key=lambda skill: (0 if skill.lower() in job_text else 1, skill.lower()))
    experience = list(resume.get("experience") or [])
    experience_sorted = sorted(
        experience,
        key=lambda item: -_overlap(
            " ".join(
                [
                    str(item.get("title") or ""),
                    str(item.get("company") or ""),
                    " ".join(item.get("bullets") or []),
                ]
            ),
            job_text,
        ),
    )
    base_summary = _plain(resume.get("summary_html") or "") or sanitize_text(resume.get("headline") or "", 300)
    relevant = [skill for skill in skills_sorted if skill.lower() in job_text][:6]
    role_bits = []
    if experience_sorted:
        top = experience_sorted[0]
        if top.get("title") or top.get("company"):
            role_bits.append(
                " ".join(part for part in [top.get("title") or "", f"at {top['company']}" if top.get("company") else ""] if part).strip()
            )
    summary = base_summary
    target = f"Targeting {job.get('title') or 'this role'} at {job.get('company') or 'this employer'}."
    if relevant:
        target += " Relevant skills already on the resume: " + ", ".join(relevant) + "."
    if role_bits:
        target += " Recent role: " + role_bits[0] + "."
    if summary:
        summary = f"{target} {summary}"
    else:
        summary = target

    # The model may reorder emphasis, but its output is used only when it stays within known facts.
    llm = provider or get_llm_provider()
    tailored_note = ""
    if llm is not None:
        try:
            raw = llm.complete(
                "Tailor this resume to the job using only facts already present. Return JSON with summary.\n"
                f"JOB: {job.get('title')} at {job.get('company')}\n"
                f"RESUME_SKILLS: {skills}\n"
                f"HEADLINE: {resume.get('headline')}\n"
                f"SUMMARY: {base_summary}",
                system="Return compact JSON only. Do not add employers, dates, degrees, or skills.",
            )
            parsed = json.loads(raw)
            candidate = sanitize_text(str(parsed.get("summary") or ""), 1200)
            from app.services.ai_resume import trim_unsupported

            facts = " ".join(
                [
                    base_summary,
                    " ".join(skills),
                    resume.get("headline") or "",
                    resume.get("full_name") or "",
                    " ".join(resume.get("certifications") or []),
                    " ".join(
                        f"{item.get('title', '')} {item.get('company', '')} {item.get('dates', '')} {' '.join(item.get('bullets') or [])}"
                        for item in (resume.get("experience") or [])
                    ),
                ]
            )
            kept, removed = trim_unsupported(candidate, facts)
            if kept:
                summary = f"{target} {kept}"
                if removed:
                    noun = "claim" if removed == 1 else "claims"
                    tailored_note = f"AI summary trimmed: removed {removed} unsupported {noun}."
            elif candidate:
                tailored_note = "AI summary used resume facts after unsupported claims remained."
        except Exception as exc:  # noqa: BLE001
            candidate = ""
            tailored_note = f"AI error: {str(exc)[:160]}. Used the resume summary."

    from app.services.requirements import extract_requirements, map_requirements, tailor_to_requirements

    mapped = map_requirements(extract_requirements(job, llm), resume)
    emphasized = tailor_to_requirements({**resume, "experience": experience_sorted, "skills": skills_sorted}, mapped)
    met = [item["text"] for item in mapped if item.get("status") == "met"]
    if met:
        summary = f"{summary} Requirements already evidenced: {', '.join(met[:4])}."

    tailored = dict(resume)
    tailored["summary_html"] = sanitize_html(f"<p>{sanitize_text(summary, 1200)}</p>")
    tailored["skills"] = emphasized.get("skills") or skills_sorted or list(resume.get("skills") or [])
    tailored["experience"] = emphasized.get("experience") or experience_sorted or list(resume.get("experience") or [])
    from app.services.requirements import keep_full_resume

    tailored = keep_full_resume(resume, tailored)
    tailored["requirements_match"] = mapped
    tailored["education"] = tailored.get("education") or list(resume.get("education") or [])
    tailored["certifications"] = tailored.get("certifications") or list(resume.get("certifications") or [])
    tailored["projects"] = tailored.get("projects") or list(resume.get("projects") or [])
    tailored["metrics"] = list(resume.get("metrics") or [])
    tailored["phone"] = resume.get("phone") or ""
    tailored["location"] = resume.get("location") or ""
    tailored["website"] = resume.get("website") or ""
    tailored["email"] = resume.get("email") or ""
    tailored["full_name"] = resume.get("full_name") or ""
    tailored["headline"] = resume.get("headline") or ""
    tailored["target_job"] = {"title": job.get("title"), "company": job.get("company")}
    tailored["materials_version"] = 4
    company = job.get("company") or "your team"
    title = job.get("title") or "the open role"
    letter_bits = [f"I am applying for {title} at {company}."]
    if base_summary:
        letter_bits.append(base_summary)
    if relevant:
        letter_bits.append("My resume lists " + ", ".join(relevant) + ".")
    if met:
        letter_bits.append("I can support these posting requirements from my record: " + ", ".join(met[:4]) + ".")
    if experience_sorted and (experience_sorted[0].get("company") or experience_sorted[0].get("title")):
        top = experience_sorted[0]
        letter_bits.append(
            "My experience includes "
            + " ".join(part for part in [top.get("title") or "", f"at {top.get('company')}" if top.get("company") else ""] if part)
            + "."
        )
    answered = [item for item in (resume.get("behavioral_qa") or []) if (item.get("a") or "").strip()]
    if answered:
        letter_bits.append("From my own answers: " + sanitize_text(answered[0].get("a") or "", 280))
    tailored["full_name"] = resume.get("full_name") or tailored.get("full_name")
    tailored["email"] = resume.get("email") or tailored.get("email")
    tailored["cover_letter"] = " ".join(letter_bits)
    tailored["qa_answers"] = resume.get("behavioral_qa") or []
    tailored["projects"] = resume.get("projects") or []
    tailored["ai_note"] = tailored_note or resume.get("ai_note") or ""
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

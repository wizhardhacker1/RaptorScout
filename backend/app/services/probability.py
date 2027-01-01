"""Explainable interview-probability estimate from stored signals."""

from __future__ import annotations

from typing import Any


def _tokens(text: str) -> set[str]:
    return {part for part in (text or "").lower().replace("/", " ").split() if len(part) > 2}


def interview_probability(
    *,
    match_score: int,
    resume: dict[str, Any],
    job: dict[str, Any],
    history: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    reasons: list[str] = []
    score = max(0, min(100, int(match_score or 0)))
    estimate = int(round(score * 0.45))
    reasons.append(f"Match score {score} contributes {estimate} points.")

    job_text = f"{job.get('title', '')} {job.get('description', '')}".lower()
    graph = resume.get("candidate_graph") or {}
    skills = [str(skill).lower() for skill in (resume.get("skills") or graph.get("skills") or [])]
    overlap = [skill for skill in skills if skill and skill in job_text]
    skill_pts = min(15, len(overlap) * 3)
    estimate += skill_pts
    reasons.append(
        f"Skill overlap ({', '.join(overlap[:4])}) adds {skill_pts}."
        if overlap
        else "No skill overlap with this posting, so skills add 0."
    )

    title = (resume.get("headline") or "").lower()
    title_pts = 8 if title and any(word in (job.get("title") or "").lower() for word in title.split() if len(word) > 3) else 0
    estimate += title_pts
    reasons.append("Headline overlaps the job title." if title_pts else "Headline does not overlap the job title.")

    matched_profile = str(job.get("matched_profile") or resume.get("matched_profile") or "")
    if matched_profile:
        from app.services.career_profiles import profile_hits

        hits = profile_hits(matched_profile, f"{job.get('title', '')} {job.get('description', '')}")
        profile_pts = 6 if hits else 0
        estimate += profile_pts
        reasons.append(
            f"Selected profile {matched_profile} matches this posting."
            if profile_pts
            else f"Selected profile {matched_profile} does not overlap this posting."
        )

    education = resume.get("education") or []
    edu_pts = 5 if education else 0
    estimate += edu_pts
    reasons.append("Education is listed on the resume." if edu_pts else "No education is listed.")

    experience = resume.get("experience") or []
    exp_pts = min(8, len(experience) * 4)
    estimate += exp_pts
    reasons.append(f"{len(experience)} experience entries add {exp_pts}.")

    profile = resume.get("behavioral_profile") or {}
    strengths = profile.get("strengths") or graph.get("behavioral_strengths") or []
    answers = [item for item in (resume.get("behavioral_qa") or []) if (item.get("a") or "").strip()]
    if strengths:
        answers = answers or [{"a": " ".join(strengths)}]
    behavior_pts = 0
    if answers:
        answer_text = " ".join((item.get("a") or "") for item in answers).lower()
        hits = [word for word in ("team", "customer", "patient", "lead", "deadline", "conflict") if word in answer_text and word in job_text]
        behavior_pts = 6 if hits or answers else 0
        if answers:
            behavior_pts = 4 + min(4, len(hits))
    estimate += behavior_pts
    reasons.append(
        f"Behavioral answers add {behavior_pts}."
        if answers
        else "No behavioral answers yet, so that signal adds 0."
    )

    remote_job = bool(job.get("remote")) or "remote" in (job.get("location") or "").lower()
    location = (resume.get("location") or (graph.get("location") or {}).get("label") or "").lower()
    from app.services.geocode import normalize_location

    home = normalize_location(resume.get("location") or (graph.get("location") or {}).get("label") or "")
    job_place = normalize_location(job.get("location") or "")
    same_city = bool(home.get("city") and job_place.get("city") and home["city"] == job_place["city"])
    loc_pts = 5 if remote_job or same_city or (location and location in (job.get("location") or "").lower()) else 0
    estimate += loc_pts
    reasons.append("Location or remote fit adds 5." if loc_pts else "Location fit is unclear, so it adds 0.")

    gaps = [item.get("text") for item in (job.get("requirements_match") or resume.get("requirements_match") or []) if item.get("status") == "gap" and item.get("text")]
    if gaps:
        gap_pts = -min(12, len(gaps) * 3)
        estimate += gap_pts
        reasons.append(f"Requirement gaps ({', '.join(gaps[:3])}) subtract {abs(gap_pts)}.")
    elif job.get("requirements_match") or resume.get("requirements_match"):
        reasons.append("No requirement gaps were found on this posting.")

    history = history or []
    source = job.get("source") or ""
    relevant = [row for row in history if row.get("source") == source or row.get("title") == job.get("title")]
    interviewed = [row for row in relevant if row.get("status") in {"interview", "offer", "hired"}]
    if len(relevant) >= 3:
        rate = len(interviewed) / len(relevant)
        hist_pts = int(round(rate * 10))
        estimate += hist_pts
        reasons.append(f"Your past outcomes for this board or role add {hist_pts}.")
    else:
        reasons.append("Not enough of your own outcomes yet to adjust the estimate.")

    estimate = max(0, min(100, estimate))
    if estimate >= 70:
        band, label = "high", "High"
    elif estimate >= 45:
        band, label = "possible", "Possible"
    else:
        band, label = "low", "Low"
    return {
        "score": estimate,
        "band": band,
        "label": label,
        "estimate": True,
        "reasons": reasons[:4],
    }

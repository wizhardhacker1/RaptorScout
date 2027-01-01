from __future__ import annotations

import re
from typing import Any


def _tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9+#.]{2,}", (text or "").lower())}


def _rule(name: str, passed: bool, weight: int, contribution: int, detail: str) -> dict[str, Any]:
    return {
        "rule": name,
        "result": "pass" if passed else "fail",
        "weight": weight,
        "contribution": contribution,
        "detail": detail,
    }


def score_job(resume: dict[str, Any], prefs: dict[str, Any], job: dict[str, Any]) -> tuple[int, list[str]]:
    score, explanation, _breakdown = score_job_detailed(resume, prefs, job)
    return score, explanation


def score_job_detailed(
    resume: dict[str, Any], prefs: dict[str, Any], job: dict[str, Any]
) -> tuple[int, list[str], dict[str, Any]]:
    rules: list[dict[str, Any]] = []
    explanation: list[str] = []
    score = 0

    company = (job.get("company") or "").strip()
    blacklist = [c.lower() for c in (prefs.get("company_blacklist") or [])]
    blocked = company.lower() in blacklist
    if blocked:
        rules.append(_rule("blacklist", False, 100, 0, f"Company '{company}' is blacklisted."))
        breakdown = {
            "score": 0,
            "blocked": True,
            "skip_reason": f"Company '{company}' is blacklisted.",
            "rules": rules,
            "matched_skills": [],
            "missing_skills": [],
        }
        return 0, [breakdown["skip_reason"]], breakdown
    rules.append(_rule("blacklist", True, 0, 0, "Company is not blacklisted."))

    from app.services.target_roles import match_role, normalize_roles, role_titles

    roles = normalize_roles(prefs.get("target_roles") or [])
    titles = [t.lower() for t in (role_titles(roles) or prefs.get("target_titles") or []) if t]
    job_title = (job.get("title") or "").lower()
    title_hit = any(t in job_title or job_title in t or any(part in job_title for part in t.split() if len(part) > 3) for t in titles) if titles else True
    if titles:
        contrib = 35 if title_hit else 0
        score += contrib
        detail = (
            f"Title '{job.get('title')}' matches a target title."
            if title_hit
            else f"Title '{job.get('title')}' is outside target titles."
        )
        rules.append(_rule("title", title_hit, 35, contrib, detail))
        explanation.append(detail)
    else:
        score += 20
        rules.append(_rule("title", True, 20, 20, "No target titles set; title scored neutrally."))
        explanation.append("No target titles set; title scored neutrally.")

    matched_role, role_hits = match_role(roles, job) if roles else ("", 0)
    matched_profile = matched_role
    if roles:
        profile_pts = 20 if matched_role and role_hits else 0
        score += profile_pts
        detail = f"Matched role: {matched_role}." if profile_pts else "Job does not match any target role."
        rules.append(_rule("role", bool(profile_pts), 20, profile_pts, detail))
        explanation.append(detail)

    graph = resume.get("candidate_graph") or {}
    skills = [s.lower() for s in (resume.get("skills") or graph.get("skills") or [])]
    desc_tokens = _tokens(job.get("description") or "") | _tokens(job.get("title") or "")
    overlap = [s for s in skills if s in desc_tokens or any(part in desc_tokens for part in s.split())]
    missing = [s for s in skills if s not in overlap]
    if skills:
        ratio = len(overlap) / max(len(skills), 1)
        skill_pts = int(round(35 * min(ratio * 1.6, 1.0)))
        score += skill_pts
        detail = ("Skill overlap: " + ", ".join(overlap[:8]) + ".") if overlap else "No direct skill overlap with the posting."
        rules.append(_rule("skills", bool(overlap), 35, skill_pts, detail))
        explanation.append(detail)
    else:
        rules.append(_rule("skills", False, 35, 0, "Resume has no skills listed."))
        explanation.append("Resume has no skills listed.")

    remote_only = bool(prefs.get("remote_only"))
    job_remote = bool(job.get("remote")) or "remote" in (job.get("location") or "").lower()
    job_hybrid = "hybrid" in (job.get("location") or "").lower() or "hybrid" in (job.get("description") or "").lower()
    locations = [loc.lower() for loc in (prefs.get("locations") or [])]
    job_loc = (job.get("location") or "").lower()
    settings = [item.lower() for item in (prefs.get("work_settings") or []) if item]
    if not settings and remote_only:
        settings = ["remote"]
    from app.services.geocode import miles_between, normalize_location

    job_place = normalize_location(job.get("location") or "")
    near = False
    if prefs.get("location_lat") is not None and job_place.get("lat") is not None:
        near = miles_between(float(prefs["location_lat"]), float(prefs["location_lon"]), float(job_place["lat"]), float(job_place["lon"])) <= float(prefs.get("radius_miles") or 25)
    relocate = bool(prefs.get("willing_to_relocate"))
    relocate_place = normalize_location(prefs.get("relocate_to") or "")
    relocate_hit = bool(relocate and relocate_place.get("matched") and relocate_place.get("city") and relocate_place["city"].lower() in job_loc)
    text_hit = bool(locations and any(loc in job_loc for loc in locations))
    wants_remote = "remote" in settings
    wants_hybrid = "hybrid" in settings
    wants_onsite = "on-site" in settings or "onsite" in settings
    if settings:
        loc_pass = (
            (job_remote and wants_remote)
            or (job_hybrid and wants_hybrid and (near or text_hit or relocate or not prefs.get("location_label")))
            or ((not job_remote) and wants_onsite and (near or text_hit or relocate or not locations))
            or (job_remote and wants_hybrid)
        )
        detail = "Work setting and location fit the selected preferences." if loc_pass else "Work setting or location is outside the selected preferences."
    elif remote_only:
        loc_pass = job_remote
        detail = "Role is remote, matching remote-only preference." if loc_pass else "Role is not remote while remote-only is set."
    else:
        loc_pass = job_remote or not locations or text_hit or near or relocate_hit
        detail = "Location/remote rules satisfied." if loc_pass else "Location does not match preferred locations."
    if job_remote and prefs.get("timezone") and prefs["timezone"].split("/")[-1].lower() not in (job.get("description") or "").lower() and "utc" not in (job.get("description") or "").lower():
        detail += f" Remote time zone preference is {prefs['timezone']}."
    contrib = 15 if loc_pass else 0
    score += contrib
    rules.append(_rule("location", loc_pass, 15, contrib, detail))
    explanation.append(detail)

    min_salary = int(prefs.get("min_salary") or 0)
    job_sal = job.get("salary_max") or job.get("salary_min")
    if min_salary:
        if job_sal is None:
            score += 5
            rules.append(_rule("salary", True, 15, 5, "Posting has no salary; salary treated as unknown."))
            explanation.append("Posting has no salary; salary treated as unknown.")
        elif int(job_sal) >= min_salary:
            score += 15
            rules.append(_rule("salary", True, 15, 15, f"Posted compensation meets minimum ${min_salary:,}."))
            explanation.append(f"Posted compensation meets minimum ${min_salary:,}.")
        else:
            rules.append(_rule("salary", False, 15, 0, f"Posted compensation is below minimum ${min_salary:,}."))
            explanation.append(f"Posted compensation is below minimum ${min_salary:,}.")
    else:
        score += 10
        rules.append(_rule("salary", True, 10, 10, "No minimum salary set."))
        explanation.append("No minimum salary set.")

    senior_tokens = ("senior", "staff", "principal", "lead")
    wants_senior = any(any(tok in t for tok in senior_tokens) for t in titles)
    job_senior = any(tok in job_title for tok in senior_tokens)
    if wants_senior:
        senior_pass = job_senior
        contrib = 5 if senior_pass else 0
        detail = "Seniority matches the target titles." if senior_pass else "Posting seniority is below the target titles."
    else:
        senior_pass = True
        contrib = 0
        detail = "No seniority constraint set."
    score += contrib
    rules.append(_rule("seniority", senior_pass, 5, contrib, detail))
    explanation.append(detail)

    answers = [item for item in (resume.get("behavioral_qa") or []) if (item.get("a") or "").strip()]
    strengths = ((resume.get("behavioral_profile") or {}).get("strengths") or [])
    if strengths and not answers:
        answers = [{"a": " ".join(strengths)}]
    if answers:
        answer_tokens = _tokens(" ".join(item.get("a") or "" for item in answers))
        behavior_hit = bool(answer_tokens & desc_tokens)
        contrib = 4 if behavior_hit else 2
        score += contrib
        detail = "Behavioral answers overlap the posting." if behavior_hit else "Behavioral answers are on file."
        rules.append(_rule("behavioral", True, 4, contrib, detail))
        explanation.append(detail)
    else:
        rules.append(_rule("behavioral", False, 4, 0, "No behavioral answers yet."))

    score = max(0, min(100, score))
    explanation.append(f"Composite match score: {score}.")
    breakdown = {
        "score": score,
        "blocked": False,
        "skip_reason": "",
        "rules": rules,
        "matched_skills": overlap,
        "missing_skills": missing,
        "matched_profile": matched_profile,
        "matched_role": matched_role,
    }
    return score, explanation, breakdown

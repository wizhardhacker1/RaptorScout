from __future__ import annotations

import re
from typing import Any


def _tokens(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9+#.]{2,}", (text or "").lower())}


def score_job(resume: dict[str, Any], prefs: dict[str, Any], job: dict[str, Any]) -> tuple[int, list[str]]:
    explanation: list[str] = []
    score = 0

    company = (job.get("company") or "").strip()
    blacklist = [c.lower() for c in (prefs.get("company_blacklist") or [])]
    if company.lower() in blacklist:
        return 0, [f"Company '{company}' is blacklisted."]

    titles = [t.lower() for t in (prefs.get("target_titles") or []) if t]
    job_title = (job.get("title") or "").lower()
    title_hit = any(t in job_title or job_title in t for t in titles) if titles else True
    if titles:
        if title_hit:
            score += 35
            explanation.append(f"Title '{job.get('title')}' matches a target title.")
        else:
            explanation.append(f"Title '{job.get('title')}' is outside target titles.")
    else:
        score += 20
        explanation.append("No target titles set; title scored neutrally.")

    skills = [s.lower() for s in (resume.get("skills") or [])]
    desc_tokens = _tokens(job.get("description") or "") | _tokens(job.get("title") or "")
    overlap = [s for s in skills if s in desc_tokens or any(part in desc_tokens for part in s.split())]
    if skills:
        ratio = len(overlap) / max(len(skills), 1)
        skill_pts = int(round(35 * min(ratio * 1.6, 1.0)))
        score += skill_pts
        if overlap:
            explanation.append("Skill overlap: " + ", ".join(overlap[:8]) + ".")
        else:
            explanation.append("No direct skill overlap with the posting.")
    else:
        explanation.append("Resume has no skills listed.")

    remote_only = bool(prefs.get("remote_only"))
    job_remote = bool(job.get("remote")) or "remote" in (job.get("location") or "").lower()
    locations = [loc.lower() for loc in (prefs.get("locations") or [])]
    job_loc = (job.get("location") or "").lower()
    if remote_only:
        if job_remote:
            score += 15
            explanation.append("Role is remote, matching remote-only preference.")
        else:
            explanation.append("Role is not remote while remote-only is set.")
    else:
        if job_remote or not locations or any(loc in job_loc for loc in locations):
            score += 15
            explanation.append("Location/remote rules satisfied.")
        else:
            explanation.append("Location does not match preferred locations.")

    min_salary = int(prefs.get("min_salary") or 0)
    job_sal = job.get("salary_max") or job.get("salary_min")
    if min_salary:
        if job_sal is None:
            score += 5
            explanation.append("Posting has no salary; salary treated as unknown.")
        elif int(job_sal) >= min_salary:
            score += 15
            explanation.append(f"Posted compensation meets minimum ${min_salary:,}.")
        else:
            explanation.append(f"Posted compensation is below minimum ${min_salary:,}.")
    else:
        score += 10
        explanation.append("No minimum salary set.")

    score = max(0, min(100, score))
    explanation.append(f"Composite match score: {score}.")
    return score, explanation

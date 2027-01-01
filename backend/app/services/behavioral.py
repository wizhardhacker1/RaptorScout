"""Behavioral question bank. Answers are stored only when the user writes them."""

from __future__ import annotations

QUESTIONS = [
    {"id": "teamwork", "theme": "Teamwork", "levels": {
        "entry": "Tell us about a time you helped a classmate, coworker, or teammate finish something.",
        "professional": "Tell us about a time you helped a team deliver work that one person could not finish alone.",
        "clinical": "Tell us about a time you coordinated with other clinicians or staff to care for someone.",
    }},
    {"id": "conflict", "theme": "Conflict", "levels": {
        "entry": "Tell us about a disagreement at school or work and how you handled it.",
        "professional": "Tell us about a workplace disagreement and how you reached a workable outcome.",
        "clinical": "Tell us about a disagreement over a care plan and how you handled it.",
    }},
    {"id": "leadership", "theme": "Leadership", "levels": {
        "entry": "Tell us about a time you took responsibility for a task without being asked.",
        "professional": "Tell us about a time you led a piece of work and what you did when it slipped.",
        "clinical": "Tell us about a time you directed care or a shift when the usual lead was unavailable.",
    }},
    {"id": "problem", "theme": "Problem solving", "levels": {
        "entry": "Tell us about a problem you solved with the information you had.",
        "professional": "Tell us about a hard problem at work, what you tried, and what happened.",
        "clinical": "Tell us about a clinical or operational problem you worked through.",
    }},
    {"id": "reliability", "theme": "Reliability", "levels": {
        "entry": "Tell us about a time you kept a commitment when it was inconvenient.",
        "professional": "Tell us about a time you met a deadline or coverage need that others were counting on.",
        "clinical": "Tell us about a time you maintained safe coverage or follow-through for a patient or team.",
    }},
    {"id": "customer", "theme": "Customer focus", "levels": {
        "entry": "Tell us about a time you helped a customer, patient, or visitor.",
        "professional": "Tell us about a time you handled a difficult customer or stakeholder.",
        "clinical": "Tell us about a time you explained a hard update to a patient or family.",
    }},
    {"id": "pressure", "theme": "Pressure", "levels": {
        "entry": "Tell us about a busy day and how you decided what to do first.",
        "professional": "Tell us about a high-pressure period and how you kept the work accurate.",
        "clinical": "Tell us about a high-acuity or high-volume period and how you prioritized.",
    }},
    {"id": "learning", "theme": "Learning", "levels": {
        "entry": "Tell us about something new you learned so you could do a task.",
        "professional": "Tell us about a skill you learned on the job and how you used it.",
        "clinical": "Tell us about a protocol or skill you learned and then used in practice.",
    }},
]


def level_for(experience_level: str) -> str:
    if experience_level in {"high_school", "entry_level", "college"}:
        return "entry"
    if experience_level in {"licensed_clinical"}:
        return "clinical"
    return "professional"


def bank_for(experience_level: str = "") -> list[dict]:
    level = level_for(experience_level)
    return [
        {"id": item["id"], "theme": item["theme"], "question": item["levels"][level], "level": level}
        for item in QUESTIONS
    ]


def strength_summary(answers: list[dict]) -> str:
    themes = []
    for item in answers:
        answer = (item.get("a") or "").strip()
        question = (item.get("q") or "").strip()
        if answer and question:
            themes.append(question)
    if not themes:
        return ""
    return "Answered questions cover: " + "; ".join(themes[:4]) + "."

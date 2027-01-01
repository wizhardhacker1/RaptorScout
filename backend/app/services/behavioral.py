"""Optional behavioral assessment. Scores are strengths, not a diagnosis."""

from __future__ import annotations

LIKERT = [
    {"id": "c1", "trait": "conscientiousness", "text": "I finish tasks I start, even when they take longer than expected."},
    {"id": "c2", "trait": "conscientiousness", "text": "I keep my work organized and check it before I hand it off."},
    {"id": "t1", "trait": "teamwork", "text": "I change my plan when a teammate has a better way to finish the work."},
    {"id": "t2", "trait": "teamwork", "text": "I share credit and help others meet a shared deadline."},
    {"id": "l1", "trait": "leadership", "text": "I step in to coordinate work when a group does not have a clear next step."},
    {"id": "l2", "trait": "leadership", "text": "I explain the goal so other people can act without waiting for me."},
    {"id": "s1", "trait": "stress_tolerance", "text": "I stay accurate when the day is busy or the request changes."},
    {"id": "s2", "trait": "stress_tolerance", "text": "I recover quickly after a setback and keep the next task moving."},
    {"id": "u1", "trait": "customer_orientation", "text": "I listen for what a customer, patient, or coworker actually needs."},
    {"id": "u2", "trait": "customer_orientation", "text": "I follow up until the other person knows what will happen next."},
]

SJT = [
    {
        "id": "sjt_team",
        "trait": "teamwork",
        "prompt": "A teammate misses a handoff the day before a deadline. What do you do first?",
        "choices": [
            {"id": "a", "text": "Tell the group and split the remaining work.", "score": 5},
            {"id": "b", "text": "Finish only your own part and wait.", "score": 2},
            {"id": "c", "text": "Redo their part without telling anyone.", "score": 3},
        ],
    },
    {
        "id": "sjt_stress",
        "trait": "stress_tolerance",
        "prompt": "Two urgent requests arrive at the same time. What do you do?",
        "choices": [
            {"id": "a", "text": "Rank them by impact and say which one starts first.", "score": 5},
            {"id": "b", "text": "Start both and finish neither on time.", "score": 2},
            {"id": "c", "text": "Ignore both until someone asks again.", "score": 1},
        ],
    },
    {
        "id": "sjt_customer",
        "trait": "customer_orientation",
        "prompt": "Someone is upset about a delay you did not cause. What do you do?",
        "choices": [
            {"id": "a", "text": "Acknowledge the delay and give the next update time.", "score": 5},
            {"id": "b", "text": "Explain why it is not your fault.", "score": 2},
            {"id": "c", "text": "Transfer them without an update.", "score": 1},
        ],
    },
]

TRAITS = ["conscientiousness", "teamwork", "leadership", "stress_tolerance", "customer_orientation"]


def bank_for(experience_level: str = "") -> list[dict]:
    return [{"id": item["id"], "theme": item["trait"], "question": item["text"], "kind": "likert"} for item in LIKERT]


def assessment() -> dict:
    return {
        "likert": LIKERT,
        "sjt": SJT,
        "scale": ["Strongly disagree", "Disagree", "Neutral", "Agree", "Strongly agree"],
        "note": "These items are public-domain IPIP-style statements. Results are work strengths, not a clinical diagnosis.",
    }


def score_assessment(answers: dict) -> dict:
    totals = {trait: [] for trait in TRAITS}
    for item in LIKERT:
        raw = answers.get(item["id"])
        try:
            value = int(raw)
        except (TypeError, ValueError):
            continue
        if 1 <= value <= 5:
            totals[item["trait"]].append(value)
    for item in SJT:
        choice = str(answers.get(item["id"]) or "")
        match = next((option for option in item["choices"] if option["id"] == choice), None)
        if match:
            totals[item["trait"]].append(int(match["score"]))
    scores = {}
    strengths = []
    for trait, values in totals.items():
        if not values:
            continue
        score = round(sum(values) / len(values), 2)
        scores[trait] = score
        if score >= 4:
            strengths.append(trait.replace("_", " "))
    return {
        "scores": scores,
        "strengths": strengths,
        "summary": ("Strengths: " + ", ".join(strengths)) if strengths else "No scored strengths yet.",
        "diagnosis": False,
    }

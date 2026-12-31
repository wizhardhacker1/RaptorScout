from __future__ import annotations

BLOCKED = (
    "bartender",
    "bartending",
    "barback",
    "cocktail",
    "alcohol",
    "cannabis",
    "dispensary",
    "nightclub",
    "bouncer",
    "security guard",
    "adult entertainment",
    "must be 18",
    "must be 21",
    "over 18",
    "over 21",
    "18+",
    "21+",
)


def minor_blocked(job: dict) -> str:
    hay = " ".join(
        str(job.get(key) or "") for key in ("title", "description", "company")
    ).lower()
    for term in BLOCKED:
        if term in hay:
            return f"minor-safe filter excluded role requiring 18+: {term}"
    return ""

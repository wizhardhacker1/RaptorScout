from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "taxonomy_data" / "onet_occupations.json"


@lru_cache
def load_taxonomy() -> dict:
    return json.loads(DATA.read_text(encoding="utf-8"))


def search_occupations(query: str, limit: int = 12) -> list[dict]:
    q = (query or "").strip().lower()
    data = load_taxonomy()
    rows = data["occupations"]
    if not q:
        return rows[:limit]
    scored = []
    for row in rows:
        hay = " ".join([row["title"], *row.get("alternate_titles", [])]).lower()
        if q in hay:
            rank = 0 if row["title"].lower().startswith(q) else 1
            scored.append((rank, row["title"], row))
    scored.sort(key=lambda item: (item[0], item[1]))
    return [item[2] for item in scored[:limit]]


def keywords_for(code: str) -> list[str]:
    for row in load_taxonomy()["occupations"]:
        if row["code"] == code:
            titles = [row["title"], *row.get("alternate_titles", [])[:4]]
            return titles
    return []

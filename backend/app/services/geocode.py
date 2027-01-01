"""Offline location normalization. No network calls."""

from __future__ import annotations

import json
import math
import re
from functools import lru_cache
from pathlib import Path

ZIP_RE = re.compile(r"\b(\d{5})(?:-\d{4})?\b")
CITY_STATE_RE = re.compile(r"\b([A-Za-z .'-]+),\s*([A-Za-z]{2})\b")


@lru_cache
def _places() -> list[dict]:
    path = Path(__file__).resolve().parent / "places.json"
    return list(json.loads(path.read_text(encoding="utf-8")).get("places") or [])


def _label(place: dict) -> str:
    bits = [place.get("city") or "", place.get("state") or ""]
    label = ", ".join(bit for bit in bits if bit)
    if place.get("zip"):
        label = f"{label} {place['zip']}".strip()
    return label


def normalize_location(query: str) -> dict:
    text = re.sub(r"\s+", " ", (query or "").strip())
    empty = {"label": "", "city": "", "state": "", "zip": "", "lat": None, "lon": None, "timezone": "", "matched": False}
    if not text or text.lower() in {"remote", "anywhere"}:
        return {**empty, "label": "Remote" if text else "", "matched": bool(text)}
    places = _places()
    zip_match = ZIP_RE.search(text)
    if zip_match:
        found = next((place for place in places if place["zip"] == zip_match.group(1)), None)
        if found:
            return {
                "label": _label(found),
                "city": found["city"],
                "state": found["state"],
                "zip": found["zip"],
                "lat": found["lat"],
                "lon": found["lon"],
                "timezone": found["tz"],
                "matched": True,
            }
    city_state = CITY_STATE_RE.search(text)
    if city_state:
        city = city_state.group(1).strip().lower()
        state = city_state.group(2).strip().upper()
        found = next((place for place in places if place["city"].lower() == city and place["state"] == state), None)
        if found:
            return {
                "label": f"{found['city']}, {found['state']}",
                "city": found["city"],
                "state": found["state"],
                "zip": found["zip"],
                "lat": found["lat"],
                "lon": found["lon"],
                "timezone": found["tz"],
                "matched": True,
            }
    lowered = text.lower()
    found = next((place for place in places if place["city"].lower() == lowered or place["city"].lower() in lowered), None)
    if found:
        return {
            "label": f"{found['city']}, {found['state']}",
            "city": found["city"],
            "state": found["state"],
            "zip": found["zip"],
            "lat": found["lat"],
            "lon": found["lon"],
            "timezone": found["tz"],
            "matched": True,
        }
    return empty


def miles_between(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    radius = 3958.8
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    hav = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * radius * math.asin(min(1, math.sqrt(hav)))

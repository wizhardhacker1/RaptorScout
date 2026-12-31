from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass
class DiscoveredJob:
    source: str
    external_id: str
    company: str
    title: str
    location: str = ""
    remote: bool = False
    salary_min: int | None = None
    salary_max: int | None = None
    url: str = ""
    apply_url: str = ""
    description: str = ""
    raw: dict[str, Any] = field(default_factory=dict)


class JobSource(Protocol):
    name: str

    def fetch(self, prefs: dict[str, Any]) -> list[DiscoveredJob]: ...

from __future__ import annotations

import json
import os
from typing import Any, Protocol

import httpx

from app.config import get_settings
from app.ssrf import SSRFError, validate_public_url


class LLMProvider(Protocol):
    name: str

    def complete(self, prompt: str, *, system: str = "") -> str: ...


class MockLLMProvider:
    """Deterministic provider used in tests, CI, and whenever no API key is set."""

    name = "mock"

    def complete(self, prompt: str, *, system: str = "") -> str:
        seed = abs(hash(prompt + system)) % 10_000
        lower = prompt.lower()
        if "interview" in lower:
            return json.dumps(
                {
                    "questions": [
                        "Walk through a recent project that matches this role.",
                        "How do you measure success in this function?",
                        "Describe a time you unblocked a cross-functional delivery.",
                    ],
                    "talking_points": [
                        "Tie accomplishments to the job's stated outcomes.",
                        "Quote metrics from the master resume.",
                    ],
                    "seed": seed,
                }
            )
        if "tailor" in lower or "resume" in lower:
            return json.dumps(
                {
                    "summary": "Results-focused operator aligning experience to this role's requirements.",
                    "highlighted_skills": ["execution", "communication", "ownership"],
                    "seed": seed,
                }
            )
        return json.dumps({"text": "ok", "seed": seed})


class OpenAICompatProvider:
    name = "openai_compat"

    def __init__(self, base_url: str, api_key: str, model: str):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model

    def complete(self, prompt: str, *, system: str = "") -> str:
        settings = get_settings()
        if settings.llm_force_mock or settings.testing or os.getenv("CI") or os.getenv("PYTEST_CURRENT_TEST"):
            raise RuntimeError("real LLM calls are disabled in test/CI")
        validate_public_url(self.base_url + "/chat/completions")
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system or "You are a precise career writing assistant."},
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.2,
        }
        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
        with httpx.Client(timeout=30.0) as client:
            resp = client.post(self.base_url + "/chat/completions", json=payload, headers=headers)
            resp.raise_for_status()
            data = resp.json()
        return data["choices"][0]["message"]["content"]


def provider_for_user(db, user_id: str) -> LLMProvider:
    """Prefer the user's Integrations LLM key, then the server key, then the mock."""
    settings = get_settings()
    if settings.llm_force_mock or settings.testing or os.getenv("CI") or os.getenv("PYTEST_CURRENT_TEST"):
        return MockLLMProvider()
    from app.models import UserIntegration
    from app.services.integrations import load_config

    row = (
        db.query(UserIntegration)
        .filter(UserIntegration.user_id == user_id, UserIntegration.provider == "llm")
        .one_or_none()
    )
    config = load_config(row) if row else {}
    api_key = str(config.get("api_key") or "")
    if api_key:
        base = str(config.get("base_url") or settings.llm_base_url)
        model = str(config.get("model") or settings.llm_model)
        try:
            validate_public_url(base)
        except SSRFError:
            return get_llm_provider()
        return OpenAICompatProvider(base, api_key, model)
    return get_llm_provider()


def get_llm_provider() -> LLMProvider:
    settings = get_settings()
    force_mock = (
        settings.llm_force_mock
        or settings.testing
        or os.getenv("CI")
        or os.getenv("PYTEST_CURRENT_TEST")
        or not settings.llm_api_key
        or settings.llm_provider == "mock"
    )
    if force_mock:
        return MockLLMProvider()
    try:
        validate_public_url(settings.llm_base_url)
    except SSRFError:
        return MockLLMProvider()
    return OpenAICompatProvider(settings.llm_base_url, settings.llm_api_key, settings.llm_model)

from __future__ import annotations

import json
import os
from typing import Any, Protocol

import httpx

from app.config import get_settings
from app.ssrf import SSRFError, validate_llm_url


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
        if "parse this resume" in lower:
            from app.services.resume_parse import profile_from_text

            marker = "RESUME_TEXT:"
            text = prompt.split(marker, 1)[1] if marker in prompt else prompt
            profile = profile_from_text(text)
            profile["summary"] = profile.get("summary") or " ".join(text.split()[:40])
            return json.dumps(profile)
        if "critique this resume" in lower:
            proposals = []
            for line in prompt.splitlines():
                bullet = line.strip(" -•")
                if len(bullet) > 40 and not any(ch.isdigit() for ch in bullet) and "RESUME" not in bullet and "TARGET" not in bullet:
                    proposals.append({
                        "section": "experience",
                        "original": bullet[:500],
                        "proposed": bullet[:480].rstrip(".") + ".",
                        "flag": "Add a real metric if you have one. This rewrite does not invent a number.",
                    })
                if len(proposals) >= 4:
                    break
            return json.dumps(
                {
                    "critique": "Several bullets describe the work without a result. Add a metric you can support.",
                    "proposals": proposals,
                }
            )
        if "write a resume summary" in lower:
            from app.services.ai_resume import fallback_summary
            from app.services.resume_parse import profile_from_text

            facts = prompt.split("numbers.", 1)[-1].strip()
            return fallback_summary(profile_from_text(facts), facts)
        if "tailor" in lower or "resume" in lower:
            summary = ""
            if "SUMMARY:" in prompt:
                summary = prompt.split("SUMMARY:", 1)[1].strip().split("\n", 1)[0][:400]
            return json.dumps(
                {
                    "summary": summary or "Experience aligned to this role using only facts already on the resume.",
                    "highlighted_skills": [],
                    "seed": seed,
                }
            )
        if "suggest target job roles" in lower:
            title = "Software engineer"
            if "clinic" in lower or "scheduling" in lower:
                title = "Clinic operations lead"
            return json.dumps({"roles": [{"title": title, "keywords": [], "seniority": "mid", "reason": f"Resume evidence supports {title}."}]})
        if "extract job requirements" in lower:
            return json.dumps({"requirements": []})
        if "behavioral profile" in lower:
            return json.dumps({"summary": "Strengths below come only from the answers that were submitted."})
        return json.dumps({"text": "ok", "seed": seed})


PROVIDER_DEFAULTS = {
    "xai": {"base_url": "https://api.x.ai/v1", "model": "grok-4-1-fast-non-reasoning"},
    "openai": {"base_url": "https://api.openai.com/v1", "model": "gpt-4.1-mini"},
    "anthropic": {"base_url": "https://api.anthropic.com", "model": "claude-sonnet-4-5"},
    "openai_compat": {"base_url": "", "model": ""},
}


def resolve_llm_config(config: dict) -> tuple[str, str, str, str]:
    provider = str(config.get("provider") or "xai")
    if provider not in PROVIDER_DEFAULTS:
        provider = "xai"
    defaults = PROVIDER_DEFAULTS[provider]
    base = str(config.get("base_url") or defaults["base_url"])
    model = str(config.get("model") or defaults["model"])
    key = str(config.get("api_key") or "")
    return provider, base, model, key


class AnthropicProvider:
    name = "anthropic"

    def __init__(self, base_url: str, api_key: str, model: str):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model

    def complete(self, prompt: str, *, system: str = "") -> str:
        if not live_llm_allowed():
            raise RuntimeError("real LLM calls are disabled in test/CI")
        validate_llm_url(self.base_url + "/v1/messages")
        payload: dict[str, Any] = {
            "model": self.model,
            "max_tokens": 4000,
            "system": system or "You are a precise career writing assistant.",
            "messages": [{"role": "user", "content": prompt}],
        }
        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        }
        with httpx.Client(timeout=30.0) as client:
            resp = client.post(self.base_url + "/v1/messages", json=payload, headers=headers)
            resp.raise_for_status()
            data = resp.json()
        parts = data.get("content") or []
        return "".join(part.get("text") or "" for part in parts if isinstance(part, dict))


class OpenAICompatProvider:
    name = "openai_compat"

    def __init__(self, base_url: str, api_key: str, model: str):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model

    def complete(self, prompt: str, *, system: str = "") -> str:
        if not live_llm_allowed():
            raise RuntimeError("real LLM calls are disabled in test/CI")
        validate_llm_url(self.base_url + "/chat/completions")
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


def live_llm_allowed() -> bool:
    """CI and pytest stay mocked unless a test opts into a mocked HTTP provider."""
    if os.getenv("LLM_PROVIDER_HTTP_MOCK") == "1":
        return True
    settings = get_settings()
    if settings.llm_force_mock or settings.testing or os.getenv("CI") or os.getenv("PYTEST_CURRENT_TEST"):
        return False
    return True


def provider_status(db, user_id: str) -> dict:
    settings = get_settings()
    from app.models import UserIntegration
    from app.services.integrations import load_config

    row = (
        db.query(UserIntegration)
        .filter(UserIntegration.user_id == user_id, UserIntegration.provider == "llm")
        .one_or_none()
    )
    config = load_config(row) if row else {}
    provider, _base, model, api_key = resolve_llm_config(config)
    configured = bool(api_key or settings.llm_api_key)
    live = live_llm_allowed() and configured
    if not live_llm_allowed():
        label = f"Mock AI: {provider if api_key else 'mock'} / {model or settings.llm_model}"
    elif not configured:
        label = "AI not configured"
    else:
        label = f"Live AI: {provider} / {model or settings.llm_model}"
    return {
        "configured": configured,
        "live": live,
        "mode": "live" if live else "mock",
        "provider": provider if api_key else (settings.llm_provider or "mock"),
        "model": model if api_key else settings.llm_model,
        "label": label,
    }


def provider_for_user(db, user_id: str) -> LLMProvider:
    """Prefer the user's Integrations LLM key, then the server key, then the mock."""
    settings = get_settings()
    if not live_llm_allowed():
        return MockLLMProvider()
    from app.models import UserIntegration
    from app.services.integrations import load_config

    row = (
        db.query(UserIntegration)
        .filter(UserIntegration.user_id == user_id, UserIntegration.provider == "llm")
        .one_or_none()
    )
    config = load_config(row) if row else {}
    provider, base, model, api_key = resolve_llm_config(config)
    if api_key and base and model:
        try:
            validate_llm_url(base)
        except SSRFError:
            return get_llm_provider()
        if provider == "anthropic":
            return AnthropicProvider(base, api_key, model)
        return OpenAICompatProvider(base, api_key, model)
    return get_llm_provider()


def get_llm_provider() -> LLMProvider:
    settings = get_settings()
    force_mock = (not live_llm_allowed()) or not settings.llm_api_key
    if force_mock:
        return MockLLMProvider()
    try:
        validate_llm_url(settings.llm_base_url)
    except SSRFError:
        return MockLLMProvider()
    return OpenAICompatProvider(settings.llm_base_url, settings.llm_api_key, settings.llm_model)

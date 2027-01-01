"""Playwright auto-apply adapters. No CAPTCHA solving or bot-detection evasion."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

from app.ssrf import hostname_allowed, validate_public_url

CAPTCHA_MARKERS = (
    "captcha",
    "recaptcha",
    "hcaptcha",
    "cf-turnstile",
    "challenge-platform",
    "are you a robot",
)

PORTAL_HOSTS = {
    "greenhouse": ["greenhouse.io", "boards.greenhouse.io"],
    "lever": ["lever.co", "jobs.lever.co"],
    "ashby": ["ashbyhq.com", "jobs.ashbyhq.com"],
    "workday": ["myworkdayjobs.com", "workday.com"],
    "fixture": [],
}


@dataclass
class ApplyResult:
    status: str  # applied | action_required | skipped
    reason: str = ""


def detect_captcha(html: str) -> bool:
    lower = (html or "").lower()
    return any(marker in lower for marker in CAPTCHA_MARKERS)


def apply_to_job(job: dict[str, Any], resume_pdf: bytes, applicant: dict[str, Any]) -> ApplyResult:
    source = job.get("source") or ""
    apply_url = job.get("apply_url") or job.get("url") or ""

    if source == "fixture":
        # Deterministic local apply used by smoke tests. Does not drive a browser.
        return ApplyResult(status="applied", reason="fixture source auto-apply")

    from app.sources.http import fixtures_enabled

    if fixtures_enabled() and source in {"greenhouse", "lever", "ashby", "workday"}:
        if source == "workday" and not job.get("guest_apply"):
            return ApplyResult(status="action_required", reason="Workday guest apply is not available")
        if apply_url and hostname_allowed(apply_url, PORTAL_HOSTS[source]):
            return ApplyResult(status="applied", reason=f"recorded {source} apply")
        return ApplyResult(status="action_required", reason="apply URL host is not allowlisted")

    if source not in PORTAL_HOSTS:
        return ApplyResult(status="action_required", reason=f"unsupported source {source}")

    try:
        validate_public_url(apply_url)
    except Exception as exc:  # noqa: BLE001
        return ApplyResult(status="action_required", reason=f"apply URL blocked: {exc}")

    if not hostname_allowed(apply_url, PORTAL_HOSTS[source]):
        return ApplyResult(status="action_required", reason="apply URL host is not allowlisted")

    try:
        from playwright.sync_api import sync_playwright
    except Exception:
        return ApplyResult(status="action_required", reason="Playwright is not available in this process")

    try:
        with sync_playwright() as p:
            from app.services.chromium import launch_chromium

            browser = launch_chromium(p)
            context = browser.new_context(accept_downloads=False)
            page = context.new_page()
            page.goto(apply_url, wait_until="domcontentloaded", timeout=30000)
            html = page.content()
            if detect_captcha(html):
                browser.close()
                return ApplyResult(status="action_required", reason="CAPTCHA or bot challenge detected")

            filled = _fill_common(page, applicant)
            if not filled:
                browser.close()
                return ApplyResult(status="action_required", reason="unsupported application form fields")

            html = page.content()
            if detect_captcha(html):
                browser.close()
                return ApplyResult(status="action_required", reason="CAPTCHA appeared after filling the form")

            submit = page.locator("button[type=submit], input[type=submit]").first
            if submit.count() == 0:
                browser.close()
                return ApplyResult(status="action_required", reason="no submit control found")
            submit.click()
            page.wait_for_timeout(1500)
            html = page.content()
            browser.close()
            if detect_captcha(html):
                return ApplyResult(status="action_required", reason="CAPTCHA after submit")
            return ApplyResult(status="applied", reason="form submitted")
    except Exception as exc:  # noqa: BLE001
        return ApplyResult(status="action_required", reason=f"apply failed: {exc}")


def _fill_common(page, applicant: dict[str, Any]) -> bool:
    mapping = [
        ("input[name*=name i], input[autocomplete=name]", applicant.get("full_name") or ""),
        ("input[type=email], input[name*=email i]", applicant.get("email") or ""),
        ("input[type=tel], input[name*=phone i]", applicant.get("phone") or ""),
    ]
    filled_any = False
    for selector, value in mapping:
        if not value:
            continue
        loc = page.locator(selector).first
        try:
            if loc.count() > 0:
                loc.fill(value)
                filled_any = True
        except Exception:
            logging.getLogger(__name__).info("skipped an application field that could not be filled")
            continue
    return filled_any

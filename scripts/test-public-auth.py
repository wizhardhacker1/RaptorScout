#!/usr/bin/env python3
"""Drive login, register, and MFA through Caddy on a public-style host."""

from __future__ import annotations

import os
import sys
import time

import pyotp
from playwright.sync_api import sync_playwright

BASE = os.environ.get("PUBLIC_AUTH_BASE", "https://public.raptorscout.test")
HOST = os.environ.get("PUBLIC_AUTH_HOST", "public.raptorscout.test")
PASSWORD = "CorrectHorseBattery1"


def fail(message: str) -> None:
    raise SystemExit(message)


def assert_alive(page, label: str) -> None:
    body = page.inner_text("body")
    if "This page couldn’t load" in body or "This page couldn't load" in body:
        fail(f"{label}: Next.js error page rendered")
    if "127.0.0.1:8000" in body:
        fail(f"{label}: page leaked the internal backend URL")


def main() -> int:
    email = f"public-auth-{int(time.time())}@example.com"
    blocked: list[str] = []

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            headless=True,
            args=[
                "--ignore-certificate-errors",
                f"--host-resolver-rules=MAP {HOST} 127.0.0.1",
            ],
        )
        context = browser.new_context(ignore_https_errors=True)
        page = context.new_page()
        page.on(
            "request",
            lambda req: blocked.append(req.url) if "127.0.0.1:8000" in req.url or "localhost:8000" in req.url else None,
        )

        page.goto(f"{BASE}/login", wait_until="networkidle")
        assert_alive(page, "login page")
        page.fill('input[name="email"]', "nobody@example.com")
        page.fill('input[name="password"]', "wrongpassword12")
        page.click("button.auth-submit")
        page.wait_for_timeout(1500)
        assert_alive(page, "failed login")
        if "Invalid credentials" not in page.inner_text("body"):
            fail("failed login did not stay on the sign-in form")

        page.goto(f"{BASE}/register", wait_until="networkidle")
        page.fill('input[name="full_name"]', "Public Auth")
        page.fill('input[name="email"]', email)
        page.fill('input[name="password"]', PASSWORD)
        page.click("button.auth-submit")
        page.wait_for_url("**/mfa/setup", timeout=15000)
        try:
            page.wait_for_selector("text=Secret:", timeout=15000)
        except Exception as exc:
            fail(f"MFA setup did not show a secret: {page.inner_text('body')[:500]} ({exc})")
        assert_alive(page, "mfa setup")
        secret_line = page.locator("text=Secret:").inner_text()
        secret = secret_line.split("Secret:", 1)[1].strip()
        if not secret:
            fail("MFA setup did not show a secret")

        page.fill('input[name="code"]', pyotp.TOTP(secret).now())
        page.click("button.auth-submit")
        page.wait_for_selector("text=Continue to onboarding", timeout=15000)
        assert_alive(page, "mfa verify setup")
        page.click("text=Continue to onboarding")
        page.wait_for_url("**/onboarding", timeout=15000)
        assert_alive(page, "onboarding")

        page.get_by_role("link", name="Integrations", exact=True).click()
        page.wait_for_url("**/integrations", timeout=15000)
        if "/integrations" not in page.url:
            fail("integrations bounced back to onboarding")
        page.get_by_role("link", name="Preferences", exact=True).click()
        page.wait_for_url("**/preferences", timeout=15000)
        page.goto(f"{BASE}/system", wait_until="networkidle")
        if "/system" not in page.url:
            fail("system bounced back to onboarding")
        page.goto(f"{BASE}/onboarding", wait_until="networkidle")

        answers = {
            "life_stage": "experienced",
            "location": "Austin",
            "work_authorization": "yes",
            "roles": "Engineer at Acme, 2020 to 2024",
            "skills": "python, sql",
        }
        for _ in range(8):
            if page.locator("text=Career targeting").count():
                break
            prompt = page.locator("form.panel p").inner_text()
            answer = "experienced"
            if "Where do you want to work" in prompt:
                answer = answers["location"]
            elif "authorized to work" in prompt:
                answer = answers["work_authorization"]
            elif "List roles" in prompt:
                answer = answers["roles"]
            elif "List skills" in prompt:
                answer = answers["skills"]
            page.fill("textarea", answer)
            page.click("text=Save answer")
            page.wait_for_timeout(400)
        page.wait_for_selector("text=Career targeting", timeout=15000)
        page.click("text=Save targets")
        page.wait_for_selector("text=Finish and discover jobs", timeout=15000)
        page.click("text=Finish and discover jobs")
        page.wait_for_url("**/tracker", timeout=20000)
        assert_alive(page, "tracker after onboarding")
        page.get_by_role("link", name="Integrations", exact=True).click()
        page.wait_for_url("**/integrations", timeout=15000)
        if "/integrations" not in page.url:
            fail("integrations bounced after onboarding")
        page.get_by_role("link", name="Applications", exact=True).click()
        page.wait_for_url("**/tracker", timeout=15000)
        if "/tracker" not in page.url:
            fail("tracker bounced after onboarding")

        page.goto(f"{BASE}/login", wait_until="networkidle")
        # A fresh login needs the session cleared.
        context.clear_cookies()
        page.goto(f"{BASE}/login", wait_until="networkidle")
        page.fill('input[name="email"]', email)
        page.fill('input[name="password"]', PASSWORD)
        page.click("button.auth-submit")
        page.wait_for_url("**/mfa/verify", timeout=15000)
        assert_alive(page, "mfa verify page")
        page.fill('input[name="code"]', pyotp.TOTP(secret).now())
        page.click("button.auth-submit")
        page.wait_for_url("**/tracker", timeout=15000)
        assert_alive(page, "login after onboarding")
        page.get_by_role("link", name="Integrations", exact=True).click()
        page.wait_for_url("**/integrations", timeout=15000)
        if "/integrations" not in page.url:
            fail("integrations bounced after login")

        browser.close()

    if blocked:
        fail("browser requested the internal backend: " + ", ".join(blocked))
    print("public auth flow ok", email)
    return 0


if __name__ == "__main__":
    sys.exit(main())

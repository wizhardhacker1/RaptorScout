#!/usr/bin/env python3
"""Playwright flow: existing pipeline card, resume upload, builder edit, materials viewer and PDF."""

from __future__ import annotations

import io
import os
import sys
import time
from pathlib import Path

import pyotp
from playwright.sync_api import sync_playwright
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from tests.make_resume_pdf import write_resume_pdf  # noqa: E402

BASE = os.environ.get("MATERIALS_BASE", "https://localhost")
HOST = os.environ.get("MATERIALS_HOST", "localhost")
PASSWORD = "CorrectHorseBattery1"
PDF = Path("/tmp/realistic_resume.pdf")

SKILLS = ["scheduling", "intake", "training", "reporting", "python"]
ENTRIES = [
    "Jordan Hale",
    "Clinic Operations Lead",
    "Northline Health",
    "Jan 2021",
    "Scheduling Analyst",
    "Brightpath Clinics",
    "Jun 2018",
    "Bachelor's degree",
    "State University",
    "2018",
    "Certified Medical Assistant",
    "Clinic intake dashboard",
    "Austin, TX",
    "512-555-0148",
]
BULLETS = [
    "Built the daily intake board used by 14 coordinators.",
    "Cut referral handoff time from 3 days to 1 day.",
    "Trained 9 new coordinators on the intake checklist.",
    "Wrote the escalation path for missed referrals.",
    "Reviewed 40 charts each week for missing consent forms.",
    "Kept the on-call roster current for nights and weekends.",
    "Led the Friday staffing huddle for two clinic sites.",
    "Maintained the appointment template for 6 providers.",
    "Reduced double-booked slots by 18 percent.",
    "Published the weekly no-show report.",
    "Documented the reminder script used by the front desk.",
    "Coordinated interpreter requests for Spanish visits.",
    "Shipped the dashboard used by both clinic sites.",
    "Added a missing-consent flag for the morning huddle.",
]


def fail(message: str) -> None:
    raise SystemExit(message)


def main() -> int:
    write_resume_pdf(PDF)
    email = f"materials-{int(time.time())}@example.com"
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            headless=True,
            args=["--ignore-certificate-errors", f"--host-resolver-rules=MAP {HOST} 127.0.0.1"],
        )
        context = browser.new_context(ignore_https_errors=True)
        page = context.new_page()
        page.goto(f"{BASE}/register", wait_until="networkidle")
        page.fill('input[name="full_name"]', "Jordan Hale")
        page.fill('input[name="email"]', email)
        page.fill('input[name="password"]', PASSWORD)
        page.click("button.auth-submit")
        page.wait_for_url("**/mfa/setup", timeout=15000)
        page.wait_for_selector("text=Secret:", timeout=15000)
        secret = page.locator("text=Secret:").inner_text().split("Secret:", 1)[1].strip()
        page.fill('input[name="code"]', pyotp.TOTP(secret).now())
        page.click("button.auth-submit")
        page.wait_for_selector("text=Continue to onboarding", timeout=15000)
        page.click("text=Continue to onboarding")
        page.wait_for_url("**/onboarding", timeout=15000)
        page.get_by_role("button", name="Skip for now", exact=True).click()
        page.wait_for_url("**/tracker", timeout=20000)
        page.get_by_role("button", name="Discover jobs", exact=True).click()
        page.wait_for_selector("text=View submitted materials", timeout=60000)
        if page.locator("text=View submitted materials").count() == 0:
            fail("no pipeline card existed before the resume upload")
        page.goto(f"{BASE}/resume", wait_until="networkidle")
        page.wait_for_url("**/profile/resume", timeout=15000)
        page.set_input_files('input[type="file"]', str(PDF))
        page.wait_for_timeout(1000)
        if page.locator("text=Replace with upload").count():
            page.click("text=Replace with upload")
        try:
            page.wait_for_function(
                """() => {
                  const values = [...document.querySelectorAll('input')].map((input) => input.value);
                  return values.includes('Northline Health') && values.includes('Brightpath Clinics');
                }""",
                timeout=45000,
            )
        except Exception:
            fail("builder did not show parsed companies")
        builder = page.inner_text("body")
        if os.environ.get("MATERIALS_REQUIRE_LIVE") == "1" and ("Mock AI" in builder or "AI error" in builder or "Used basic parsing" in builder):
            fail("builder did not complete the live provider path")
        page.fill('input[placeholder="Headline"]', "Clinic Operations Lead")
        page.get_by_role("button", name="Save resume", exact=True).click()
        page.wait_for_timeout(1500)
        page.goto(f"{BASE}/tracker", wait_until="networkidle")
        page.locator("text=View submitted materials").first.click()
        page.wait_for_url("**/materials", timeout=15000)
        page.wait_for_selector("text=Experience", timeout=15000)
        body = page.inner_text("body")
        if "Requirements match" not in body:
            fail("materials viewer missing requirements-aware match panel")
        for bullet in BULLETS:
            if bullet not in body:
                fail(f"materials viewer missing bullet: {bullet}")
        for fact in ENTRIES + SKILLS:
            if fact not in body:
                fail(f"materials viewer missing {fact}")
        if "Generated from resume version" not in body:
            fail("materials viewer missing resume version label")
        if "Selected results" in body or "None listed." in body:
            fail("materials viewer rendered an empty section")
        if os.environ.get("MATERIALS_REQUIRE_LIVE") == "1" and ("Mock AI" in body or "AI error" in body or "Used basic parsing" in body):
            fail("live provider path did not complete cleanly")
        pdf_url = page.locator('a[href*="/pdf/download"]').get_attribute("href")
        pdf_bytes = page.request.get(f"{BASE}{pdf_url}").body()
        pdf_text = "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(pdf_bytes)).pages)
        for bullet in BULLETS:
            if bullet not in pdf_text:
                fail(f"materials PDF missing bullet: {bullet}")
        for fact in ENTRIES + SKILLS:
            if fact not in pdf_text:
                fail(f"materials PDF missing {fact}")
        page.goto(f"{BASE}/tracker", wait_until="networkidle")
        discover = page.get_by_role("button", name="Discover jobs", exact=True)
        if discover.count():
            discover.click()
            page.wait_for_selector("text=View submitted materials", timeout=60000)
        page.goto(f"{BASE}/tracker", wait_until="networkidle")
        page.locator("text=View submitted materials").first.click()
        page.wait_for_selector("text=Experience", timeout=15000)
        fresh = page.inner_text("body")
        if "Requirements match" not in fresh:
            fail("newly discovered materials missing requirements-aware match panel")
        for bullet in BULLETS:
            if bullet not in fresh:
                fail(f"newly discovered materials missing bullet: {bullet}")
        for fact in ENTRIES + SKILLS:
            if fact not in fresh:
                fail(f"newly discovered materials missing {fact}")
        browser.close()
    print("materials flow ok", email)
    return 0


if __name__ == "__main__":
    sys.exit(main())

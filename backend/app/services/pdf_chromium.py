"""Headless Chromium PDF renderer. JavaScript off; only data: requests allowed."""

from __future__ import annotations

from playwright.sync_api import sync_playwright

from app.services.chromium import launch_chromium


def _allow_request(url: str) -> bool:
    return url.startswith("data:")


def render_pdf_chromium(html: str) -> bytes:
    with sync_playwright() as p:
        browser = launch_chromium(p)
        context = browser.new_context(java_script_enabled=False)
        page = context.new_page()

        def _gate(route):
            if _allow_request(route.request.url):
                route.continue_()
            else:
                route.abort()

        page.route("**/*", _gate)
        page.set_content(html, wait_until="load")
        pdf = page.pdf(format="Letter", print_background=True, prefer_css_page_size=True)
        browser.close()
    if not pdf.startswith(b"%PDF"):
        raise RuntimeError("Chromium did not return a PDF")
    return pdf

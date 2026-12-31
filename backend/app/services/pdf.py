from __future__ import annotations

import base64
import os
from html import escape
from typing import Any

from app.config import get_settings
from app.sanitize import sanitize_html, sanitize_text


def _li(items: list[str]) -> str:
    return "".join(f"<li>{escape(sanitize_text(i, 500))}</li>" for i in items if i)


def render_resume_html(resume: dict[str, Any], job: dict[str, Any] | None = None) -> str:
    name = escape(sanitize_text(resume.get("full_name") or resume.get("headline") or "Candidate", 200))
    headline = escape(sanitize_text(resume.get("headline") or "", 300))
    contact_bits = [
        sanitize_text(resume.get("email") or "", 320),
        sanitize_text(resume.get("phone") or "", 40),
        sanitize_text(resume.get("location") or "", 200),
        sanitize_text(resume.get("website") or "", 300),
    ]
    contact = " · ".join(escape(b) for b in contact_bits if b)
    summary = sanitize_html(resume.get("summary_html") or "")
    target = ""
    if job:
        target = (
            f"<p class='target'>Tailored for {escape(sanitize_text(job.get('title') or '', 200))} "
            f"at {escape(sanitize_text(job.get('company') or '', 200))}</p>"
        )

    exp_html = []
    for item in resume.get("experience") or []:
        bullets = item.get("bullets") or []
        exp_html.append(
            "<section class='block'>"
            f"<h3>{escape(sanitize_text(item.get('title') or '', 200))}</h3>"
            f"<p class='meta'>{escape(sanitize_text(item.get('company') or '', 200))} · "
            f"{escape(sanitize_text(item.get('dates') or '', 80))}</p>"
            f"<ul>{_li(bullets)}</ul>"
            "</section>"
        )

    edu_html = []
    for item in resume.get("education") or []:
        edu_html.append(
            "<p>"
            f"<strong>{escape(sanitize_text(item.get('school') or '', 200))}</strong> — "
            f"{escape(sanitize_text(item.get('degree') or '', 200))} "
            f"{escape(sanitize_text(item.get('dates') or '', 80))}"
            "</p>"
        )

    skills = ", ".join(escape(sanitize_text(s, 80)) for s in (resume.get("skills") or []))
    metrics = _li(resume.get("metrics") or [])

    return f"""<!doctype html>
<html>
<head>
<meta charset="utf-8"/>
<title>{name} Resume</title>
<style>
  @page {{ size: Letter; margin: 0.7in; }}
  body {{ font-family: "Liberation Sans", Arial, sans-serif; color: #111; font-size: 11pt; line-height: 1.35; }}
  h1 {{ font-size: 20pt; margin: 0 0 4px; }}
  h2 {{ font-size: 12pt; border-bottom: 1px solid #222; padding-bottom: 2px; margin: 16px 0 8px; letter-spacing: 0.04em; }}
  h3 {{ font-size: 11pt; margin: 0; }}
  .meta, .contact, .target {{ color: #333; margin: 2px 0 6px; }}
  ul {{ margin: 4px 0 8px 18px; padding: 0; }}
  .block {{ margin-bottom: 8px; }}
</style>
</head>
<body>
  <h1>{name}</h1>
  <p class="contact">{headline}</p>
  <p class="contact">{contact}</p>
  {target}
  <h2>Summary</h2>
  <div>{summary}</div>
  <h2>Experience</h2>
  {''.join(exp_html) or '<p>None listed.</p>'}
  <h2>Education</h2>
  {''.join(edu_html) or '<p>None listed.</p>'}
  <h2>Skills</h2>
  <p>{skills or 'None listed.'}</p>
  <h2>Metrics</h2>
  <ul>{metrics or '<li>None listed.</li>'}</ul>
</body>
</html>
"""


def _playwright_available() -> bool:
    try:
        import playwright  # noqa: F401

        return True
    except ImportError:
        return False


def html_to_pdf(html: str) -> bytes:
    """Render HTML to PDF with Chromium. API processes delegate to the worker."""
    settings = get_settings()
    local = settings.testing or os.getenv("PDF_RENDER_LOCAL") == "1"
    if local and _playwright_available():
        from app.services.pdf_chromium import render_pdf_chromium

        return render_pdf_chromium(html)
    from app.workers.tasks import render_html_pdf_b64

    encoded = render_html_pdf_b64.apply_async(args=[html]).get(timeout=90)
    return base64.b64decode(encoded)


def generate_resume_pdf(resume: dict[str, Any], job: dict[str, Any] | None = None) -> bytes:
    return html_to_pdf(render_resume_html(resume, job))

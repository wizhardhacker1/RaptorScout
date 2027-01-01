from __future__ import annotations

import base64
import os
from html import escape
from typing import Any

from app.config import get_settings
from app.sanitize import sanitize_html, sanitize_text


def _li(items: list[str]) -> str:
    return "".join(f"<li>{escape(sanitize_text(i, 2000))}</li>" for i in items if i)


def render_cover_letter_html(resume: dict[str, Any], job: dict[str, Any] | None, letter: str) -> str:
    name = escape(sanitize_text(resume.get("full_name") or resume.get("headline") or "Candidate", 200))
    contact_bits = [
        sanitize_text(resume.get("email") or "", 320),
        sanitize_text(resume.get("phone") or "", 40),
        sanitize_text(resume.get("location") or "", 200),
    ]
    contact = " · ".join(escape(b) for b in contact_bits if b)
    company = escape(sanitize_text((job or {}).get("company") or "", 200))
    title = escape(sanitize_text((job or {}).get("title") or "", 200))
    paragraphs = [escape(sanitize_text(part, 1200)) for part in re_split_paragraphs(letter)]
    body = "".join(f"<p>{part}</p>" for part in paragraphs if part)
    if not body:
        return ""
    greeting = f"Dear {company} hiring team," if company else "Dear hiring team,"
    role = f" I am writing to apply for the {title} role." if title else ""
    meta = f"{company}{(' · ' + title) if title else ''}"
    return f"""
  <section class="letter">
    <header class="band">
      <h1>{name}</h1>
      <p class="contact">{contact}</p>
    </header>
    {f'<p class="letter-meta">{meta}</p>' if meta.strip(' ·') else ''}
    <p>{greeting}{role}</p>
    {body}
    <p>Sincerely,<br/>{name}</p>
  </section>
"""


def re_split_paragraphs(text: str) -> list[str]:
    parts = [part.strip() for part in (text or "").replace("\r", "").split("\n")]
    return [part for part in parts if part] or ([text.strip()] if text and text.strip() else [])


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
    source = escape(sanitize_text(resume.get("resume_source") or "", 200))
    target = ""
    if job:
        target = (
            f"<p class='target'>Tailored for {escape(sanitize_text(job.get('title') or '', 200))} "
            f"at {escape(sanitize_text(job.get('company') or '', 200))}</p>"
        )

    exp_html = []
    for item in resume.get("experience") or []:
        bullets = [bullet for bullet in (item.get("bullets") or []) if str(bullet).strip()]
        if not any(str(item.get(key) or "").strip() for key in ("title", "company", "location", "dates")) and not bullets:
            continue
        exp_html.append(
            "<section class='role'>"
            "<table class='role-head'><tr>"
            f"<td><h3>{escape(sanitize_text(item.get('title') or '', 200))}</h3>"
            f"<p class='meta'>{escape(sanitize_text(' · '.join(part for part in [item.get('company') or '', item.get('location') or ''] if part), 240))}</p></td>"
            f"<td class='dates'>{escape(sanitize_text(item.get('dates') or '', 80))}</td>"
            "</tr></table>"
            f"<ul>{_li(bullets)}</ul>"
            "</section>"
        )

    edu_html = []
    for item in resume.get("education") or []:
        if not any(str(item.get(key) or "").strip() for key in ("school", "degree", "dates")):
            continue
        edu_html.append(
            "<table class='role-head'><tr>"
            f"<td><strong>{escape(sanitize_text(item.get('school') or item.get('degree') or '', 200))}</strong>"
            f"<p class='meta'>{escape(sanitize_text(item.get('degree') or '', 200))}</p></td>"
            f"<td class='dates'>{escape(sanitize_text(item.get('dates') or '', 80))}</td>"
            "</tr></table>"
        )

    skills = [skill for skill in (resume.get("skills") or []) if str(skill).strip()]
    chips = "".join(f"<span class='chip'>{escape(sanitize_text(skill, 80))}</span>" for skill in skills)
    metrics = _li([item for item in (resume.get("metrics") or []) if str(item).strip()])
    projects = [
        item
        for item in (resume.get("projects") or [])
        if str(item.get("name") or "").strip() or any(str(bullet).strip() for bullet in (item.get("bullets") or []))
    ]
    certifications = [item for item in (resume.get("certifications") or []) if str(item).strip()]
    letter = sanitize_text(resume.get("cover_letter") or "", 4000)
    letter_html = render_cover_letter_html(resume, job, letter) if letter else ""
    sections = []
    if summary.strip():
        sections.append(f"<h2>Summary</h2><div>{summary}</div>")
    if chips:
        sections.append(f"<h2>Skills</h2><p>{chips}</p>")
    if exp_html:
        sections.append("<h2>Experience</h2>" + "".join(exp_html))
    if projects:
        sections.append(
            "<h2>Projects</h2>"
            + "".join(
                "<section class='role'><h3>"
                + escape(sanitize_text(item.get("name") or "", 200))
                + "</h3><ul>"
                + _li(item.get("bullets") or [])
                + "</ul></section>"
                for item in projects
            )
        )
    if edu_html:
        sections.append("<h2>Education</h2>" + "".join(edu_html))
    if certifications:
        sections.append(
            "<h2>Certifications</h2><p>"
            + ", ".join(escape(sanitize_text(item, 160)) for item in certifications)
            + "</p>"
        )
    if metrics:
        sections.append(f"<h2>Selected results</h2><ul>{metrics}</ul>")
    return f"""<!doctype html>
<html>
<head>
<meta charset="utf-8"/>
<title>{name} Resume</title>
<style>
  @page {{ size: Letter; margin: 0.6in; }}
  body {{ font-family: "Liberation Sans", Arial, sans-serif; color: #1a1a1a; font-size: 10.5pt; line-height: 1.45; margin: 0; }}
  .band {{ background: #111; color: #fff; padding: 18px 22px 14px; }}
  .band h1 {{ color: #fff; margin: 0; }}
  .band .contact, .band .headline {{ color: #f2f2f2; }}
  .rule {{ height: 4px; background: #111; margin: 0 0 14px; }}
  h1 {{ font-size: 22pt; margin: 0 0 2px; letter-spacing: -0.02em; }}
  h2 {{ font-size: 10.5pt; text-transform: uppercase; letter-spacing: 0.14em; border-bottom: 1px solid #111; padding-bottom: 3px; margin: 16px 0 8px; }}
  h3 {{ font-size: 11pt; margin: 0; }}
  .meta, .contact, .target, .letter-meta, .source {{ color: #333; margin: 2px 0 6px; }}
  .headline {{ font-size: 12pt; margin: 4px 0; }}
  .wrap {{ padding: 0 4px; }}
  ul {{ margin: 4px 0 8px 18px; padding: 0; }}
  li {{ margin: 0 0 3px; }}
  .role {{ margin-bottom: 10px; }}
  .role-head {{ width: 100%; border-collapse: collapse; }}
  .dates {{ text-align: right; white-space: nowrap; color: #333; width: 28%; vertical-align: top; }}
  .chip {{ display: inline-block; border: 1px solid #111; border-radius: 999px; padding: 1px 8px; margin: 0 6px 6px 0; font-size: 9.5pt; }}
  html, body {{ height: auto; overflow: visible; }}
  .role, section {{ break-inside: auto; }}
  .letter {{ page-break-before: always; }}
  .letter p {{ margin: 0 0 10px; }}
  .letter .band {{ margin: 0 0 12px; }}
</style>
</head>
<body>
  <header class="band">
    <h1>{name}</h1>
    <p class="headline">{headline}</p>
    <p class="contact">{contact}</p>
  </header>
  <div class="rule"></div>
  <div class="wrap">
  {target}
  {f'<p class="source">Source: {source}</p>' if source else ''}
  {''.join(sections)}
  </div>
  {letter_html}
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

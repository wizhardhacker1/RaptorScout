"""Build a two-page text PDF for resume parsing tests."""

from pathlib import Path


PAGE_ONE = """Jordan Hale
Austin, TX | jordan.hale@example.com | 512-555-0148
Summary
Operations lead who ships scheduling tools and keeps clinic intake accurate.
Experience
Clinic Operations Lead | Northline Health | Jan 2021 - Present
- Built the daily intake board used by 14 coordinators.
- Cut referral handoff time from 3 days to 1 day.
- Trained 9 new coordinators on the intake checklist.
- Wrote the escalation path for missed referrals.
- Reviewed 40 charts each week for missing consent forms.
- Kept the on-call roster current for nights and weekends.
- Led the Friday staffing huddle for two clinic sites.
Scheduling Analyst | Brightpath Clinics | Jun 2018 - Dec 2020
- Maintained the appointment template for 6 providers.
- Reduced double-booked slots by 18 percent.
- Published the weekly no-show report.
- Documented the reminder script used by the front desk.
- Coordinated interpreter requests for Spanish visits.
Education
Bachelor's degree | State University | 2018
"""

PAGE_TWO = """Certifications
Certified Medical Assistant
Projects
Clinic intake dashboard
- Shipped the dashboard used by both clinic sites.
- Added a missing-consent flag for the morning huddle.
Skills
scheduling, intake, training, reporting, python
"""


def _escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _page(text: str) -> bytes:
    lines = ["BT", "/F1 11 Tf", "50 760 Td", "14 TL"]
    for line in text.splitlines():
        lines.append(f"({_escape(line)}) Tj")
        lines.append("T*")
    lines.append("ET")
    return "\n".join(lines).encode("latin-1")


def write_resume_pdf(path: Path) -> None:
    pages = [_page(PAGE_ONE), _page(PAGE_TWO)]
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R 5 0 R] /Count 2 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 7 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n" % len(pages[0]) + pages[0] + b"\nendstream",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 6 0 R /Resources << /Font << /F1 7 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n" % len(pages[1]) + pages[1] + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for index, obj in enumerate(objects, start=1):
        offsets.append(len(out))
        out.extend(f"{index} 0 obj\n".encode())
        out.extend(obj)
        out.extend(b"\nendobj\n")
    xref = len(out)
    out.extend(f"xref\n0 {len(objects) + 1}\n".encode())
    out.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        out.extend(f"{offset:010d} 00000 n \n".encode())
    out.extend(f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    path.write_bytes(out)


if __name__ == "__main__":
    write_resume_pdf(Path(__file__).resolve().parent / "fixtures" / "realistic_resume.pdf")

from __future__ import annotations

import io
import re
import zipfile

MAX_BYTES = 2_000_000
MACRO_MARKERS = ("vbaproject", "macros", "vba", "oleobject")

DEGREE_PATTERNS = (
    ("Doctorate", re.compile(r"\b(ph\.?d|doctorate|doctoral|ed\.?d)\b", re.I)),
    ("Professional degree", re.compile(r"\b(j\.?d|m\.?d|d\.?o|pharm\.?d|professional degree)\b", re.I)),
    ("Master's degree", re.compile(r"\b(master'?s|m\.?s\.?|m\.?a\.?|mba|m\.?eng)\b", re.I)),
    ("Bachelor's degree", re.compile(r"\b(bachelor'?s|b\.?s\.?|b\.?a\.?|b\.?eng)\b", re.I)),
    ("Associate's degree", re.compile(r"\b(associate'?s|a\.?a\.?|a\.?s\.?|a\.?a\.?s\.?)\b", re.I)),
    ("Certificate", re.compile(r"\b(certificate|certification)\b", re.I)),
    ("High school / GED", re.compile(r"\b(high school|ged)\b", re.I)),
)

SKILL_WORDS = (
    "python", "javascript", "typescript", "java", "sql", "postgresql", "react", "fastapi",
    "docker", "aws", "linux", "excel", "communication", "customer service", "project management",
    "nursing", "patient care", "teaching", "sales", "accounting", "writing", "copywriting",
)


class ResumeParseError(ValueError):
    pass


def parse_resume_isolated(filename: str, data: bytes) -> str:
    """Parse in a child process with CPU, memory, file, and time limits."""
    import os
    import resource
    import shutil
    # The parser child is launched with a fixed argv and no shell.
    import subprocess  # nosec B404
    import sys
    import tempfile

    if not data:
        raise ResumeParseError("empty file")
    if len(data) > MAX_BYTES:
        raise ResumeParseError("file exceeds size limit")

    def _limits() -> None:
        resource.setrlimit(resource.RLIMIT_CPU, (4, 4))
        resource.setrlimit(resource.RLIMIT_AS, (256 * 1024 * 1024, 256 * 1024 * 1024))
        resource.setrlimit(resource.RLIMIT_FSIZE, (MAX_BYTES, MAX_BYTES))
        resource.setrlimit(resource.RLIMIT_NOFILE, (32, 32))
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))

    tmp = tempfile.mkdtemp(prefix="raptorscout-resume-")
    try:
        path = os.path.join(tmp, "upload.bin")
        with open(path, "wb") as handle:
            handle.write(data)
        script = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "scripts", "parse_resume_isolated.py"))
        python = os.path.abspath(sys.executable)
        env = {
            "PATH": os.path.dirname(python),
            "HOME": tempfile.gettempdir(),
            "PYTHONPATH": os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")),
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONUNBUFFERED": "1",
        }
        try:
            proc = subprocess.run(  # nosec B603
                [python, script, filename or "resume.pdf", path],
                capture_output=True,
                timeout=5,
                check=False,
                preexec_fn=_limits,
                env=env,
                shell=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise ResumeParseError("resume parse timed out") from exc
        if proc.returncode != 0:
            detail = (proc.stderr or b"").decode("utf-8", errors="replace").strip() or "resume parse failed"
            if proc.returncode < 0:
                raise ResumeParseError("resume parse exceeded resource limits")
            raise ResumeParseError(detail[:200])
        text = (proc.stdout or b"").decode("utf-8", errors="replace").strip()
        if not text or not looks_like_resume_text(text):
            raise ResumeParseError("no extractable text")
        return text[:20000]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def parse_resume_bytes(filename: str, data: bytes) -> str:
    if not data:
        raise ResumeParseError("empty file")
    if len(data) > MAX_BYTES:
        raise ResumeParseError("file exceeds size limit")
    name = (filename or "").lower()
    if name.endswith(".docx"):
        text = _parse_docx(data)
    elif name.endswith(".pdf") or data.startswith(b"%PDF"):
        text = _parse_pdf(data)
    else:
        raise ResumeParseError("only PDF and DOCX resumes are accepted")
    if not looks_like_resume_text(text):
        raise ResumeParseError("Could not extract readable text from this file. Scanned image resumes need a text PDF or DOCX.")
    return text[:20000]


def looks_like_resume_text(text: str) -> bool:
    sample = (text or "").strip()
    if len(sample) < 20:
        return False
    letters = sum(ch.isalpha() for ch in sample)
    if letters < 12 or letters / max(len(sample), 1) < 0.45:
        return False
    if "\x00" in sample or sample.startswith("%PDF"):
        return False
    return True


def skills_from_text(text: str) -> list[str]:
    found: list[str] = []
    lower = text.lower()
    section = re.search(r"skills\s*[:\-]\s*(.+)", text, re.I)
    if section:
        for part in re.split(r"[,;/|]", section.group(1)):
            skill = part.strip(" .")
            if 1 < len(skill) < 40 and skill.lower() not in {item.lower() for item in found}:
                found.append(skill)
    for word in SKILL_WORDS:
        if re.search(rf"\b{re.escape(word)}\b", lower) and word not in {item.lower() for item in found}:
            found.append(word)
    return found[:24]


_SECTION = re.compile(
    r"^(experience|work experience|employment|professional experience|education|skills|summary|profile|objective|certifications|licenses|projects|project experience)\b[:\s]*$",
    re.I,
)
_MONTH = r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
_SEASON = r"(?:spring|summer|fall|autumn|winter)"
_POINT = rf"(?:(?:{_MONTH}|{_SEASON})\.?\s+|\d{{1,2}}[/-])?(?:19|20)\d{{2}}"
_DATE = re.compile(
    rf"{_POINT}\s*(?:[-–—]|to)\s*(?:present|current|now|{_POINT})|(?:{_SEASON}|{_MONTH})\.?\s+(?:19|20)\d{{2}}",
    re.I,
)
_DATE_ONLY = re.compile(rf"^\s*(?:{_DATE.pattern})\s*$", re.I)
_TITLE_WORDS = re.compile(
    r"\b(lead|analyst|engineer|manager|director|coordinator|nurse|specialist|developer|consultant|intern|officer|assistant|supervisor|technician|designer|teacher)\b",
    re.I,
)
_COMPANY_WORDS = re.compile(
    r"\b(inc|llc|ltd|corp|company|health|clinic|clinics|hospital|university|college|systems|group|partners|labs|school)\b",
    re.I,
)
_LOCATION = re.compile(r"^[A-Z][A-Za-z .'-]+,\s*[A-Z]{2}$")
_TRAILING_LOCATION = re.compile(r"^(?P<body>.+?),\s*(?P<location>[A-Z][A-Za-z .'-]+,\s*[A-Z]{2})$")


def _peel_location(value: str) -> tuple[str, str]:
    text = (value or "").strip()
    if _LOCATION.match(text):
        return "", text
    match = _TRAILING_LOCATION.match(text)
    if match:
        return match.group("body").strip(" ,"), match.group("location").strip()
    return text, ""


def _lines(text: str) -> list[str]:
    raw = text or ""
    if "\n" not in raw:
        raw = re.sub(
            r"\s+(Experience|Work Experience|Employment|Education|Skills|Summary)\b",
            r"\n\1\n",
            raw,
            flags=re.I,
        )
    cleaned = []
    for line in raw.splitlines():
        line = line.replace("\t", " | ")
        line = re.sub(r" {2,}", " | ", line)
        line = re.sub(r" +", " ", line).strip(" |")
        if line:
            cleaned.append(line)
    return cleaned


def profile_from_text(text: str) -> dict:
    """Pull only facts that are present in the uploaded resume text."""
    lines = _lines(text)
    sections: dict[str, list[str]] = {"header": []}
    current = "header"
    for line in lines:
        header = _SECTION.match(line)
        if header:
            current = header.group(1).lower()
            if current in {"work experience", "employment", "professional experience"}:
                current = "experience"
            if current in {"project experience"}:
                current = "projects"
            sections.setdefault(current, [])
            continue
        sections.setdefault(current, []).append(line)

    experience = _experience_from_lines(sections.get("experience") or [])

    projects: list[dict] = []
    project_pending: dict | None = None
    for line in sections.get("projects") or []:
        bullet = line.lstrip("•*-– ").strip() if line[:1] in {"•", "-", "*", "–"} else ""
        if bullet and project_pending:
            project_pending["bullets"].append(bullet[:500])
            continue
        if project_pending:
            projects.append(project_pending)
        project_pending = {"name": line[:200], "bullets": []}
    if project_pending:
        projects.append(project_pending)

    education = education_from_text(text)
    edu_lines = sections.get("education") or []
    if edu_lines:
        parsed_edu = []
        for line in edu_lines[:4]:
            dates = ""
            match = _DATE.search(line) or re.search(r"(?:19|20)\d{2}", line)
            body = line
            if match:
                dates = match.group(0)
                body = line.replace(dates, "").strip(" |-–,")
            degree = education_from_text(line)
            parts = [part.strip() for part in re.split(r"\s*[|]\s*", body) if part.strip()]
            school = parts[-1] if len(parts) > 1 else body
            degree_label = degree[0]["degree"] if degree else (parts[0] if len(parts) > 1 else "")
            parsed_edu.append(
                {
                    "school": school[:200],
                    "degree": degree_label,
                    "dates": dates[:80],
                }
            )
        if parsed_edu:
            education = parsed_edu

    certs = []
    for line in (sections.get("certifications") or sections.get("licenses") or []):
        if 2 < len(line) < 160:
            certs.append(line)
    if not certs:
        for line in lines:
            if re.search(r"\b(certified|certification|license)\b", line, re.I) and len(line) < 160:
                certs.append(line)
    section_skills = []
    for line in sections.get("skills") or []:
        for part in re.split(r"[,;/|]", line):
            skill = part.strip(" .")
            if 1 < len(skill) < 40 and skill.lower() not in {item.lower() for item in section_skills}:
                section_skills.append(skill)
    header = sections.get("header") or lines[:4]
    headline = header[0][:120] if header else ""
    summary_lines = sections.get("summary") or sections.get("profile") or []
    email_match = re.search(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", text or "")
    phone_match = re.search(r"\+?\d[\d\s().-]{7,}\d", text or "")
    location = ""
    for line in header:
        match = re.search(r"\b([A-Z][A-Za-z .'-]+,\s*[A-Z]{2})\b", line)
        if match:
            location = match.group(1)
            break
    return {
        "headline": headline,
        "summary": " ".join(summary_lines)[:800],
        "skills": section_skills or skills_from_text(text),
        "education": education,
        "experience": experience,
        "projects": projects,
        "certifications": certs,
        "email": email_match.group(0) if email_match else "",
        "phone": phone_match.group(0).strip() if phone_match else "",
        "location": location,
    }


def _split_dates(line: str) -> tuple[str, str]:
    match = _DATE.search(line or "")
    if not match:
        return "", (line or "").strip()
    dates = re.sub(r"\s+", " ", match.group(0)).strip()
    body = ((line or "")[: match.start()] + " " + (line or "")[match.end() :]).strip(" |-–,;\t")
    return dates[:80], body


def _looks_company(value: str) -> bool:
    return bool(_COMPANY_WORDS.search(value or ""))


def _looks_title(value: str) -> bool:
    return bool(_TITLE_WORDS.search(value or ""))


def _split_joined_role(text: str) -> tuple[str, str] | None:
    titles = list(_TITLE_WORDS.finditer(text or ""))
    companies = list(_COMPANY_WORDS.finditer(text or ""))
    if not titles or not companies:
        return None
    later_companies = [item for item in companies if item.start() >= titles[-1].end()]
    if later_companies:
        title = text[: titles[-1].end()].strip()
        company = text[titles[-1].end() :].strip(" ,|-")
        if title and company:
            return title, company
    earlier_companies = [item for item in companies if item.end() <= titles[0].start()]
    if earlier_companies and not (text or "").strip().lower().endswith(titles[-1].group(0).lower()):
        company = text[: earlier_companies[-1].end()].strip()
        title = text[earlier_companies[-1].end() :].strip(" ,|-")
        if title and company and len(company.split()) >= 2:
            return title, company
    return None


def _split_role(body: str) -> tuple[str, str, str]:
    text = (body or "").strip(" |-–,;\t")
    if not text:
        return "", "", ""
    if re.search(r"\sat\s", text, re.I) and "|" not in text:
        left, right = re.split(r"\sat\s", text, maxsplit=1, flags=re.I)
        return left.strip()[:200], right.strip()[:200], ""
    parts = [part.strip() for part in re.split(r"\s*[|\t]\s*|\s+[-–—]\s+", text) if part.strip()]
    if len(parts) == 1 and "," in text and not _TRAILING_LOCATION.match(text):
        parts = [part.strip() for part in text.split(",") if part.strip()]
    location = ""
    peeled = []
    for part in parts:
        body, found = _peel_location(part)
        if found and not location:
            location = found[:120]
        if body:
            peeled.append(body)
    parts = peeled
    if not parts:
        return "", "", location
    if len(parts) == 1:
        split = _split_joined_role(parts[0])
        if split:
            return split[0][:200], split[1][:200], location
        if _looks_company(parts[0]) and not _looks_title(parts[0]):
            return "", parts[0][:200], location
        return parts[0][:200], "", location
    first, second = parts[0], parts[1]
    if _looks_company(first) and (_looks_title(second) or not _looks_company(second)):
        title, company = second, first
    elif _looks_title(first) or _looks_company(second):
        title, company = first, second
    else:
        title, company = first, second
    if len(parts) > 2 and not location and _LOCATION.match(parts[2]):
        location = parts[2][:120]
    return title[:200], company[:200], location


def _experience_from_lines(lines: list[str]) -> list[dict]:
    experience: list[dict] = []
    pending: dict | None = None

    def flush() -> None:
        nonlocal pending
        if pending and (pending.get("title") or pending.get("company") or pending.get("bullets")):
            experience.append(pending)
        pending = None

    index = 0
    while index < len(lines):
        line = lines[index]
        bullet = line.lstrip("•*-– ").strip() if line[:1] in {"•", "-", "*", "–"} else ""
        if bullet and pending:
            pending["bullets"].append(bullet[:500])
            index += 1
            continue
        dates, body = _split_dates(line)
        if pending and dates and not body:
            if not pending.get("dates"):
                pending["dates"] = dates
            index += 1
            continue
        if pending and body and _LOCATION.match(body) and not pending.get("location"):
            pending["location"] = body[:120]
            index += 1
            continue
        title, company, location = _split_role(body)
        starts_role = bool(dates or (title and company) or _looks_title(body) or _looks_company(body))
        if starts_role:
            flush()
            pending = {
                "title": title,
                "company": company,
                "location": location,
                "dates": dates,
                "bullets": [],
            }
            look = index + 1
            while look < len(lines) and pending:
                nxt = lines[look]
                if nxt[:1] in {"•", "-", "*", "–"}:
                    break
                next_dates, next_body = _split_dates(nxt)
                if next_dates and not next_body and not pending.get("dates"):
                    pending["dates"] = next_dates
                    look += 1
                    continue
                if next_body and _LOCATION.match(next_body) and not pending.get("location"):
                    pending["location"] = next_body[:120]
                    look += 1
                    continue
                next_title, next_company, next_location = _split_role(next_body)
                if next_dates or (next_title and next_company):
                    break
                if not pending.get("company") and (next_company or _looks_company(next_body) or (next_title and not _looks_title(next_body))):
                    pending["company"] = (next_company or next_body)[:200]
                    if next_location and not pending.get("location"):
                        pending["location"] = next_location
                    if next_dates:
                        pending["dates"] = next_dates
                    look += 1
                    continue
                if not pending.get("title") and (next_title or _looks_title(next_body)):
                    pending["title"] = (next_title or next_body)[:200]
                    look += 1
                    continue
                break
            index = look
            continue
        if pending:
            pending["bullets"].append(line[:500])
        index += 1
    flush()
    return experience


def education_from_text(text: str) -> list[dict[str, str]]:
    normalized = text.replace("\u2019", "'").replace("\u2018", "'")
    for label, pattern in DEGREE_PATTERNS:
        if pattern.search(normalized):
            return [{"school": "", "degree": label, "dates": ""}]
    return []


def _parse_docx(data: bytes) -> str:
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as exc:
        raise ResumeParseError("invalid DOCX") from exc
    names = [n.lower() for n in archive.namelist()]
    if any(any(marker in n for marker in MACRO_MARKERS) for n in names):
        raise ResumeParseError("macros are not allowed")
    if "word/document.xml" not in archive.namelist():
        raise ResumeParseError("DOCX is missing document.xml")
    xml = archive.read("word/document.xml").decode("utf-8", errors="replace")
    xml = re.sub(r"</w:tc>", " | ", xml)
    xml = re.sub(r"</w:tr>", "\n", xml)
    xml = re.sub(r"</w:p>", "\n", xml)
    text = re.sub(r"<[^>]+>", " ", xml)
    text = re.sub(r"[ \t]+", " ", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()[:20000]


def _pdf_page_text(page) -> str:
    fragments: list[tuple[float, float, str]] = []

    def _visit(text, _cm, tm, _font, _size):
        value = (text or "").strip()
        if value:
            fragments.append((float(tm[4]), float(tm[5]), value))

    try:
        page.extract_text(visitor_text=_visit)
    except Exception:
        fragments = []
    if len(fragments) >= 8:
        xs = sorted(item[0] for item in fragments)
        mid = (xs[0] + xs[-1]) / 2
        left = [item for item in fragments if item[0] < mid - 40]
        right = [item for item in fragments if item[0] > mid + 40]
        if len(left) >= 4 and len(right) >= 4:
            def _column(items: list[tuple[float, float, str]]) -> str:
                rows: dict[int, list[tuple[float, str]]] = {}
                for x, y, value in items:
                    rows.setdefault(int(round(y)), []).append((x, value))
                lines = []
                for y in sorted(rows, reverse=True):
                    lines.append(" ".join(value for _x, value in sorted(rows[y])))
                return "\n".join(lines)

            return _column(left) + "\n" + _column(right)
    try:
        layout = page.extract_text(extraction_mode="layout") or ""
    except Exception:
        layout = ""
    return layout or (page.extract_text() or "")


def _parse_pdf(data: bytes) -> str:
    if b"/JavaScript" in data or b"/JS" in data or b"/Launch" in data or b"/EmbeddedFile" in data:
        raise ResumeParseError("PDF contains active content")
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise ResumeParseError("PDF parser is unavailable") from exc
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise ResumeParseError("encrypted PDFs are not accepted")
        pages = [_pdf_page_text(page) for page in reader.pages[:8]]
    except ResumeParseError:
        raise
    except Exception as exc:
        raise ResumeParseError("Could not read this PDF") from exc
    text = "\n".join(pages)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if not text:
        raise ResumeParseError("Could not extract readable text from this file. Scanned image resumes need a text PDF or DOCX.")
    return text[:20000]

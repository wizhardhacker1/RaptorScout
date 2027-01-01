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
_DATE = re.compile(
    r"((?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+)?(?:19|20)\d{2}\s*[-–—to]+\s*(?:present|current|(?:(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+)?(?:19|20)\d{2})",
    re.I,
)


def _lines(text: str) -> list[str]:
    raw = text or ""
    if "\n" not in raw:
        raw = re.sub(
            r"\s+(Experience|Work Experience|Employment|Education|Skills|Summary)\b",
            r"\n\1\n",
            raw,
            flags=re.I,
        )
    return [re.sub(r"\s+", " ", line).strip() for line in raw.splitlines() if line.strip()]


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

    experience: list[dict] = []
    pending: dict | None = None
    for line in sections.get("experience") or []:
        bullet = line.lstrip("•*-– ").strip() if line[:1] in {"•", "-", "*", "–"} else ""
        if bullet and pending:
            pending["bullets"].append(bullet[:500])
            continue
        dates = ""
        match = _DATE.search(line)
        body = line
        if match:
            dates = match.group(0).strip()
            body = (line[: match.start()] + " " + line[match.end() :]).strip(" |-–,")
        parts = [part.strip() for part in re.split(r"\s+[|–—]\s+|,\s+", body) if part.strip()]
        if len(parts) >= 2 or dates:
            if pending:
                experience.append(pending)
            title = parts[0][:200] if parts else body[:200]
            company = parts[1][:200] if len(parts) > 1 else ""
            pending = {"title": title, "company": company, "dates": dates[:80], "bullets": []}
        elif pending:
            pending["bullets"].append(line[:500])
    if pending:
        experience.append(pending)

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
    }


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
    xml = re.sub(r"</w:p>", "\n", xml)
    text = re.sub(r"<[^>]+>", " ", xml)
    text = re.sub(r"[ \t]+", " ", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()[:20000]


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
        pages = [(page.extract_text() or "") for page in reader.pages[:8]]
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

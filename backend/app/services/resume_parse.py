from __future__ import annotations

import io
import re
import zipfile

MAX_BYTES = 2_000_000
MACRO_MARKERS = ("vbaproject", "macros", "vba", "oleobject")


class ResumeParseError(ValueError):
    pass


def parse_resume_bytes(filename: str, data: bytes) -> str:
    if not data:
        raise ResumeParseError("empty file")
    if len(data) > MAX_BYTES:
        raise ResumeParseError("file exceeds size limit")
    name = (filename or "").lower()
    if name.endswith(".docx"):
        return _parse_docx(data)
    if name.endswith(".pdf") or data.startswith(b"%PDF"):
        return _parse_pdf(data)
    raise ResumeParseError("only PDF and DOCX resumes are accepted")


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
    text = re.sub(r"<[^>]+>", " ", xml)
    return re.sub(r"\s+", " ", text).strip()[:20000]


def _parse_pdf(data: bytes) -> str:
    if b"/JavaScript" in data or b"/JS" in data or b"/Launch" in data or b"/EmbeddedFile" in data:
        raise ResumeParseError("PDF contains active content")
    chunks = re.findall(rb"\((?:\\.|[^\\)]){2,}\)", data)
    text = " ".join(chunk[1:-1].decode("latin-1", errors="ignore") for chunk in chunks)
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        raise ResumeParseError("no extractable text")
    return text[:20000]

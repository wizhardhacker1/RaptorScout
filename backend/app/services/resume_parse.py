from __future__ import annotations

import io
import re
import zipfile

MAX_BYTES = 2_000_000
MACRO_MARKERS = ("vbaproject", "macros", "vba", "oleobject")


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
        if not text:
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

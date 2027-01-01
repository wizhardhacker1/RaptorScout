"""Build differently formatted resume fixtures for parser tests."""

from __future__ import annotations

import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent / "fixtures" / "formats"

CASES = {
    "title_first_pipes": """Jordan Hale
Experience
Clinic Operations Lead | Northline Health | Austin, TX | Jan 2021 - Present
- Built the daily intake board.
Scheduling Analyst | Brightpath Clinics | Dallas, TX | 2019-2021
- Maintained the appointment template.
Education
Bachelor's degree | State University | 2018
Skills
scheduling
""",
    "company_first_numeric": """Jordan Hale
Experience
Northline Health | Clinic Operations Lead | Austin, TX | 01/2020 - 03/2023
- Built the daily intake board.
Brightpath Clinics | Scheduling Analyst | Dallas, TX | 06/2018 - 12/2019
- Maintained the appointment template.
Education
State University | Bachelor's degree | 2018
Skills
scheduling
""",
    "separate_lines": """Jordan Hale
Experience
Clinic Operations Lead
Northline Health
Austin, TX
Jan 2021 - Present
- Built the daily intake board.
Scheduling Analyst
Brightpath Clinics
Dallas, TX
March 2020 to Current
- Maintained the appointment template.
Education
Bachelor's degree
State University
2018
Skills
scheduling
""",
    "dash_comma_location": """Jordan Hale
Experience
Northline Health - Clinic Operations Lead, Austin, TX
Jan 2021 - Present
- Built the daily intake board.
Brightpath Clinics - Scheduling Analyst, Dallas, TX
2019-2021
- Maintained the appointment template.
Education
Bachelor's degree, State University, 2018
Skills
scheduling
""",
    "season_and_tabs": "Jordan Hale\nExperience\nClinic Operations Lead\tNorthline Health\tSpring 2018\nAustin, TX\n- Built the daily intake board.\nScheduling Analyst\tBrightpath Clinics\t2019-2021\nDallas, TX\n- Maintained the appointment template.\nEducation\nBachelor's degree | State University | 2018\nSkills\nscheduling\n",
    "right_aligned_dates": """Jordan Hale
Experience
Clinic Operations Lead | Northline Health | Austin, TX                    Jan 2021 - Present
- Built the daily intake board.
Scheduling Analyst | Brightpath Clinics | Dallas, TX                      01/2019 - 12/2020
- Maintained the appointment template.
Education
Bachelor's degree | State University | 2018
Skills
scheduling
""",
}


def _pdf_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def write_pdf(path: Path, text: str, *, two_column: bool = False) -> None:
    lines = text.splitlines()
    commands = ["BT", "/F1 10 Tf"]
    if two_column:
        mid = max(1, len(lines) // 2)
        left, right = lines[:mid], lines[mid:]
        y = 760
        for line in left:
            commands.append(f"1 0 0 1 40 {y} Tm ({_pdf_escape(line)}) Tj")
            y -= 14
        y = 760
        for line in right:
            commands.append(f"1 0 0 1 330 {y} Tm ({_pdf_escape(line)}) Tj")
            y -= 14
    else:
        commands.append("50 760 Td")
        commands.append("13 TL")
        for line in lines:
            commands.append(f"({_pdf_escape(line)}) Tj")
            commands.append("T*")
    commands.append("ET")
    stream = "\n".join(commands).encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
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


def write_docx(path: Path, paragraphs: list[str], table_rows: list[list[str]] | None = None) -> None:
    body = []
    for paragraph in paragraphs:
        body.append(f"<w:p><w:r><w:t>{escape(paragraph)}</w:t></w:r></w:p>")
    if table_rows:
        body.append("<w:tbl>")
        for row in table_rows:
            body.append("<w:tr>")
            for cell in row:
                body.append(f"<w:tc><w:p><w:r><w:t>{escape(cell)}</w:t></w:r></w:p></w:tc>")
            body.append("</w:tr>")
        body.append("</w:tbl>")
    document = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body>{''.join(body)}</w:body></w:document>"
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("[Content_Types].xml", '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>')
        archive.writestr("word/document.xml", document)


def build() -> None:
    ROOT.mkdir(parents=True, exist_ok=True)
    write_pdf(ROOT / "title_first_pipes.pdf", CASES["title_first_pipes"])
    write_pdf(ROOT / "company_first_numeric.pdf", CASES["company_first_numeric"])
    write_pdf(ROOT / "separate_lines.pdf", CASES["separate_lines"])
    write_pdf(ROOT / "dash_comma_location.pdf", CASES["dash_comma_location"])
    write_pdf(ROOT / "season_and_tabs.pdf", CASES["season_and_tabs"])
    write_pdf(ROOT / "right_aligned_dates.pdf", CASES["right_aligned_dates"])
    write_pdf(ROOT / "two_column.pdf", CASES["title_first_pipes"], two_column=True)
    write_docx(
        ROOT / "docx_table.docx",
        ["Jordan Hale", "Experience"],
        [
            ["Clinic Operations Lead", "Northline Health", "Austin, TX", "Jan 2021 - Present"],
            ["Scheduling Analyst", "Brightpath Clinics", "Dallas, TX", "01/2019 – 12/2020"],
            ["Education", "Bachelor's degree", "State University"],
            ["Skills", "scheduling", ""],
        ],
    )
    write_docx(
        ROOT / "docx_season.docx",
        [
            "Jordan Hale",
            "Experience",
            "Clinic Operations Lead | Northline Health | Austin, TX | Spring 2018",
            "- Built the daily intake board.",
            "Scheduling Analyst | Brightpath Clinics | Dallas, TX | March 2020 to Current",
            "- Maintained the appointment template.",
            "Education",
            "Bachelor's degree | State University | 2018",
            "Skills",
            "scheduling",
        ],
    )


if __name__ == "__main__":
    build()

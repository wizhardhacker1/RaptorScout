from pathlib import Path

from app.services.resume_parse import parse_resume_bytes, profile_from_text
from tests.build_format_resumes import ROOT, build

EXPECTED = [
    {"company": "Northline Health", "title": "Clinic Operations Lead"},
    {"company": "Brightpath Clinics", "title": "Scheduling Analyst"},
]

FILES = [
    "title_first_pipes.pdf",
    "company_first_numeric.pdf",
    "separate_lines.pdf",
    "dash_comma_location.pdf",
    "season_and_tabs.pdf",
    "right_aligned_dates.pdf",
    "two_column.pdf",
    "docx_table.docx",
    "docx_season.docx",
]


def setup_module():
    build()


def _assert_roles(profile: dict, filename: str) -> None:
    experience = profile.get("experience") or []
    assert len(experience) >= 2, (filename, experience)
    for expected in EXPECTED:
        match = next(
            (
                item
                for item in experience
                if expected["company"] in (item.get("company") or "") and expected["title"] in (item.get("title") or "")
            ),
            None,
        )
        assert match, (filename, expected, experience)
        assert match.get("dates"), (filename, match)


def test_formatted_resumes_keep_company_title_and_dates():
    for filename in FILES:
        path = ROOT / filename
        text = parse_resume_bytes(filename, path.read_bytes())
        _assert_roles(profile_from_text(text), filename)


def test_date_formats_are_preserved():
    text = parse_resume_bytes("company_first_numeric.pdf", (ROOT / "company_first_numeric.pdf").read_bytes())
    profile = profile_from_text(text)
    dates = " ".join(item.get("dates") or "" for item in profile["experience"])
    assert "01/2020" in dates
    assert "03/2023" in dates
    table = profile_from_text(parse_resume_bytes("docx_table.docx", (ROOT / "docx_table.docx").read_bytes()))
    table_dates = " ".join(item.get("dates") or "" for item in table["experience"])
    assert "01/2019" in table_dates
    assert "12/2020" in table_dates
    season = profile_from_text(parse_resume_bytes("docx_season.docx", (ROOT / "docx_season.docx").read_bytes()))
    season_dates = " ".join(item.get("dates") or "" for item in season["experience"])
    assert "Spring 2018" in season_dates
    assert "March 2020 to Current" in season_dates or "Current" in season_dates

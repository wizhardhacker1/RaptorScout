from app.services.resume_parse import parse_resume_bytes, profile_from_text
from tests.build_format_resumes import ROOT, build

FILES = {
    "title_first_pipes.pdf": [
        {"company": "Northline Health", "title": "Clinic Operations Lead", "location": "Austin, TX", "dates": "Jan 2021 - Present"},
        {"company": "Brightpath Clinics", "title": "Scheduling Analyst", "location": "Dallas, TX", "dates": "2019-2021"},
    ],
    "company_first_numeric.pdf": [
        {"company": "Northline Health", "title": "Clinic Operations Lead", "location": "Austin, TX", "dates": "01/2020 - 03/2023"},
        {"company": "Brightpath Clinics", "title": "Scheduling Analyst", "location": "Dallas, TX", "dates": "06/2018 - 12/2019"},
    ],
    "separate_lines.pdf": [
        {"company": "Northline Health", "title": "Clinic Operations Lead", "location": "Austin, TX", "dates": "Jan 2021 - Present"},
        {"company": "Brightpath Clinics", "title": "Scheduling Analyst", "location": "Dallas, TX", "dates": "March 2020 to Current"},
    ],
    "dash_comma_location.pdf": [
        {"company": "Northline Health", "title": "Clinic Operations Lead", "location": "Austin, TX", "dates": "Jan 2021 - Present"},
        {"company": "Brightpath Clinics", "title": "Scheduling Analyst", "location": "Dallas, TX", "dates": "2019-2021"},
    ],
    "season_and_tabs.pdf": [
        {"company": "Northline Health", "title": "Clinic Operations Lead", "location": "Austin, TX", "dates": "Spring 2018"},
        {"company": "Brightpath Clinics", "title": "Scheduling Analyst", "location": "Dallas, TX", "dates": "2019-2021"},
    ],
    "right_aligned_dates.pdf": [
        {"company": "Northline Health", "title": "Clinic Operations Lead", "location": "Austin, TX", "dates": "Jan 2021 - Present"},
        {"company": "Brightpath Clinics", "title": "Scheduling Analyst", "location": "Dallas, TX", "dates": "01/2019 - 12/2020"},
    ],
    "two_column.pdf": [
        {"company": "Northline Health", "title": "Clinic Operations Lead", "location": "Austin, TX", "dates": "Jan 2021 - Present"},
        {"company": "Brightpath Clinics", "title": "Scheduling Analyst", "location": "Dallas, TX", "dates": "2019-2021"},
    ],
    "docx_table.docx": [
        {"company": "Northline Health", "title": "Clinic Operations Lead", "location": "Austin, TX", "dates": "Jan 2021 - Present"},
        {"company": "Brightpath Clinics", "title": "Scheduling Analyst", "location": "Dallas, TX", "dates": "01/2019"},
    ],
    "docx_season.docx": [
        {"company": "Northline Health", "title": "Clinic Operations Lead", "location": "Austin, TX", "dates": "Spring 2018"},
        {"company": "Brightpath Clinics", "title": "Scheduling Analyst", "location": "Dallas, TX", "dates": "March 2020 to Current"},
    ],
}


def setup_module():
    build()


def test_formatted_resumes_keep_company_title_location_and_dates():
    assert len(FILES) >= 8
    for filename, expected_roles in FILES.items():
        path = ROOT / filename
        profile = profile_from_text(parse_resume_bytes(filename, path.read_bytes()))
        experience = profile.get("experience") or []
        assert len(experience) >= 2, (filename, experience)
        for expected in expected_roles:
            match = next(
                (
                    item
                    for item in experience
                    if expected["company"] in (item.get("company") or "") and expected["title"] in (item.get("title") or "")
                ),
                None,
            )
            assert match, (filename, expected, experience)
            assert expected["location"] in (match.get("location") or ""), (filename, match)
            assert expected["dates"] in (match.get("dates") or ""), (filename, match)

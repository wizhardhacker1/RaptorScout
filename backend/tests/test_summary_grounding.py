from app.services.ai_resume import parse_resume_profile, trim_unsupported, write_summary
from app.services.tailor import tailor_resume
from tests.make_resume_pdf import PAGE_ONE, PAGE_TWO

SOURCE = PAGE_ONE + "\n" + PAGE_TWO

PARAPHRASES = [
    "Clinic operations lead with experience coordinating intake, staffing, and interpreter workflows.",
    "Operations leader who trains coordinators, keeps referral handoffs moving, and supports two clinic sites.",
    "Eight years of experience in clinic scheduling, intake, and front-desk operations.",
    "Scheduling analyst and clinic operations lead focused on accurate intake and staffing huddles.",
    "Certified medical assistant supporting clinic intake, training, and reporting.",
]

FABRICATED = (
    "Former Google engineer with 20 years of experience and a PhD from MIT. "
    "Clinic operations lead at Northline Health who trained 9 new coordinators."
)


class LiveProvider:
    name = "xai"

    def __init__(self, parse_payload: dict, summary: str):
        self.parse_payload = parse_payload
        self.summary = summary
        self.calls = 0

    def complete(self, prompt: str, *, system: str = "") -> str:
        self.calls += 1
        if "Parse this resume" in prompt:
            import json

            return json.dumps(self.parse_payload)
        return self.summary


def test_paraphrased_summaries_are_kept():
    for summary in PARAPHRASES:
        kept, removed = trim_unsupported(summary, SOURCE)
        assert removed == 0, summary
        assert kept == summary


def test_fabricated_summary_sentences_are_trimmed():
    kept, removed = trim_unsupported(FABRICATED, SOURCE)
    assert removed == 1
    assert "Google" not in kept
    assert "PhD" not in kept
    assert "Northline Health" in kept
    assert "9 new coordinators" in kept


def test_live_parse_keeps_grounded_fields_when_summary_is_paraphrased():
    provider = LiveProvider(
        {
            "headline": "Clinic Operations Lead",
            "summary": PARAPHRASES[0],
            "location": "Austin, TX",
            "phone": "512-555-0148",
            "website": "",
            "skills": ["scheduling", "intake"],
            "experience": [
                {
                    "title": "Clinic Operations Lead",
                    "company": "Northline Health",
                    "dates": "Jan 2021 - Present",
                    "bullets": ["Built the daily intake board used by 14 coordinators."],
                }
            ],
            "education": [{"school": "State University", "degree": "Bachelor's degree", "dates": "2018"}],
            "certifications": ["Certified Medical Assistant"],
            "projects": [{"name": "Clinic intake dashboard", "bullets": ["Shipped the dashboard used by both clinic sites."]}],
        },
        PARAPHRASES[1],
    )
    profile, parse_note = parse_resume_profile(SOURCE, provider)
    summary, summary_note = write_summary(profile, SOURCE, provider)
    assert parse_note == ""
    assert profile["experience"][0]["company"] == "Northline Health"
    assert "14 coordinators" in profile["experience"][0]["bullets"][0]
    assert summary == PARAPHRASES[1]
    assert summary_note == ""
    assert "AI not configured" not in summary_note


def test_live_summary_trim_reports_removed_claims():
    provider = LiveProvider({"headline": "Clinic Operations Lead", "summary": "", "experience": [], "skills": []}, FABRICATED)
    profile, _note = parse_resume_profile(SOURCE, provider)
    summary, note = write_summary(profile, SOURCE, provider)
    assert "Google" not in summary
    assert "Northline Health" in summary
    assert note == "AI summary trimmed: removed 1 unsupported claim."
    assert "AI not configured" not in note


def test_tailor_keeps_paraphrased_summary():
    class TailorProvider:
        name = "xai"

        def complete(self, prompt: str, *, system: str = "") -> str:
            return '{"summary":"Clinic operations lead who trains coordinators and supports two clinic sites."}'

    resume = {
        "headline": "Clinic Operations Lead",
        "summary_html": "<p>Operations lead who ships scheduling tools and keeps clinic intake accurate.</p>",
        "skills": ["scheduling", "intake", "training"],
        "experience": [
            {
                "title": "Clinic Operations Lead",
                "company": "Northline Health",
                "dates": "Jan 2021 - Present",
                "bullets": ["Trained 9 new coordinators on the intake checklist."],
            }
        ],
        "education": [],
        "certifications": ["Certified Medical Assistant"],
        "projects": [],
        "behavioral_qa": [],
    }
    tailored = tailor_resume(resume, {"title": "Clinic Supervisor", "company": "Aether", "description": "clinic intake"}, TailorProvider())
    assert "trains coordinators" in tailored["summary_html"]
    assert "AI not configured" not in (tailored.get("ai_note") or "")

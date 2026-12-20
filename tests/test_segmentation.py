import json
from pathlib import Path

import pytest

from fallback_parsing import build_fallback_segmentation
from schemas.segmentation import (
    ExperienceSpan,
    SectionSpan,
    Segmentation,
    repair_experiences,
    repair_sections,
    validate_segmentation,
)

FIXTURES = Path(__file__).parent / "fixtures"
CV_FIXTURE = FIXTURES / "cv_normalized_rizaldi-habibie.txt"


def load_fixture_cv_text() -> str:
    return CV_FIXTURE.read_text(encoding="utf-8")


def load_fixture_segmentation() -> Segmentation:
    return Segmentation.model_validate_json(
        (FIXTURES / "segmentation_current_cv.json").read_text(encoding="utf-8")
    )


def test_fixture_segmentation_is_valid():
    segmentation = load_fixture_segmentation()
    cv_text = load_fixture_cv_text()

    assert validate_segmentation(segmentation, len(cv_text.splitlines())) == []
    assert len(segmentation.experiences) == 7


@pytest.mark.parametrize(
    ("raw_kind", "expected"),
    [
        ("skills", "technologies"),
        ("tools", "technologies"),
        ("work", "experience"),
        ("employment", "experience"),
        ("contact", "header"),
        ("profile", "summary"),
        ("course", "other"),
        ("nonsense", "other"),
        ("experience", "experience"),
    ],
)
def test_section_kind_is_normalized(raw_kind, expected):
    section = SectionSpan(
        label="Section",
        kind=raw_kind,
        start_line=1,
        end_line=1,
    )

    assert section.kind == expected


def test_validate_rejects_missing_experiences():
    segmentation = Segmentation(candidate_name="A")

    errors = validate_segmentation(segmentation, 10)

    assert "no experiences were located" in errors


def test_validate_rejects_out_of_bounds():
    segmentation = Segmentation(
        candidate_name="A",
        experiences=[ExperienceSpan(start_line=1, end_line=99)],
    )

    errors = validate_segmentation(segmentation, 10)

    assert any("out of bounds" in error for error in errors)


def test_validate_rejects_inverted_span():
    segmentation = Segmentation(
        candidate_name="A",
        experiences=[ExperienceSpan(start_line=5, end_line=4)],
    )

    errors = validate_segmentation(segmentation, 10)

    assert any("inverted" in error for error in errors)


def test_validate_rejects_overlapping_experiences():
    segmentation = Segmentation(
        candidate_name="A",
        experiences=[
            ExperienceSpan(start_line=1, end_line=5),
            ExperienceSpan(start_line=5, end_line=8),
        ],
    )

    errors = validate_segmentation(segmentation, 10)

    assert any("not ordered or overlaps" in error for error in errors)


def test_validate_allows_touching_and_concurrent_date_ranges():
    segmentation = Segmentation(
        candidate_name="A",
        sections=[
            SectionSpan(
                label="Experience",
                kind="experience",
                start_line=1,
                end_line=10,
            )
        ],
        experiences=[
            ExperienceSpan(
                start_line=2,
                end_line=4,
                header_line=2,
                start_date="Jan 2022",
                end_date="Present",
            ),
            ExperienceSpan(
                start_line=5,
                end_line=7,
                header_line=5,
                start_date="Jan 2021",
                end_date="Jan 2022",
            ),
            ExperienceSpan(
                start_line=8,
                end_line=9,
                header_line=8,
                start_date="Nov 2019",
                end_date="Jan 2021",
            ),
        ],
    )

    assert validate_segmentation(segmentation, 10) == []


def test_repair_trims_experience_span_at_next_header():
    segmentation = Segmentation(
        candidate_name="A",
        sections=[
            SectionSpan(
                label="Experience",
                kind="experience",
                start_line=1,
                end_line=10,
            )
        ],
        experiences=[
            ExperienceSpan(start_line=2, end_line=8, header_line=2),
            ExperienceSpan(start_line=5, end_line=6, header_line=5),
            ExperienceSpan(start_line=7, end_line=9, header_line=7),
        ],
    )

    warnings = repair_experiences(segmentation)

    assert [
        (experience.start_line, experience.end_line)
        for experience in segmentation.experiences
    ] == [(2, 4), (5, 6), (7, 9)]
    assert any("trimmed experience 2..8 end_line -> 4" in item for item in warnings)
    assert validate_segmentation(segmentation, 10) == []


def test_validate_rejects_experience_outside_section():
    segmentation = Segmentation(
        candidate_name="A",
        sections=[
            SectionSpan(
                label="Experience",
                kind="experience",
                start_line=3,
                end_line=8,
            )
        ],
        experiences=[ExperienceSpan(start_line=1, end_line=2)],
    )

    errors = validate_segmentation(segmentation, 10)

    assert any("outside the experience section" in error for error in errors)


def test_validate_rejects_header_line_outside_span():
    segmentation = Segmentation(
        candidate_name="A",
        experiences=[ExperienceSpan(start_line=2, end_line=5, header_line=1)],
    )

    errors = validate_segmentation(segmentation, 10)

    assert any("header_line is outside" in error for error in errors)


def test_repair_trims_overlapping_sections():
    segmentation = Segmentation(
        candidate_name="A",
        sections=[
            SectionSpan(label="Education", kind="education", start_line=1, end_line=5),
            SectionSpan(label="Projects", kind="projects", start_line=5, end_line=8),
        ],
        experiences=[ExperienceSpan(start_line=6, end_line=7)],
    )

    warnings = repair_sections(
        segmentation,
        ["Education", "e1", "e2", "e3", "Projects", "p1", "p2", "p3"],
    )

    assert segmentation.sections[0].end_line == 4
    assert any("trimmed" in warning for warning in warnings)


def test_repair_extends_heading_only_section():
    segmentation = Segmentation(
        candidate_name="A",
        sections=[
            SectionSpan(
                label="Certifications",
                kind="certifications",
                start_line=1,
                end_line=1,
            ),
            SectionSpan(label="Projects", kind="projects", start_line=3, end_line=4),
        ],
        experiences=[ExperienceSpan(start_line=4, end_line=4)],
    )

    warnings = repair_sections(
        segmentation,
        ["Certifications", "Oracle Academy 2015", "Projects", "p1"],
    )

    assert segmentation.sections[0].end_line == 2
    assert any("extended" in warning for warning in warnings)


def test_repair_extends_trailing_content():
    segmentation = Segmentation(
        candidate_name="A",
        sections=[
            SectionSpan(label="Summary", kind="summary", start_line=1, end_line=1),
            SectionSpan(
                label="Technologies",
                kind="technologies",
                start_line=3,
                end_line=4,
            ),
        ],
        experiences=[],
    )

    warnings = repair_sections(
        segmentation,
        ["Summary", "s", "Technologies", "Languages: Go", "Tools: Terraform"],
    )

    assert segmentation.sections[-1].end_line == 5
    assert any("trailing" in warning for warning in warnings)


def test_repair_does_not_extend_into_trailing_blank_lines():
    segmentation = Segmentation(
        candidate_name="A",
        sections=[
            SectionSpan(label="Summary", kind="summary", start_line=1, end_line=2),
        ],
        experiences=[],
    )

    warnings = repair_sections(
        segmentation,
        ["Summary", "s", "", ""],
    )

    assert segmentation.sections[-1].end_line == 2
    assert not any("trailing" in warning for warning in warnings)


def test_fallback_segmentation_matches_rizaldi_cv():
    cv_text = load_fixture_cv_text()

    segmentation = build_fallback_segmentation(cv_text)

    assert segmentation.candidate_name == "Rizaldi Habibie"
    assert segmentation.path_used == "fallback"
    assert len(segmentation.experiences) == 7
    assert validate_segmentation(
        segmentation,
        len(cv_text.splitlines()),
    ) == []

    kinds = {section.kind for section in segmentation.sections}

    assert {
        "summary",
        "experience",
        "technologies",
        "education",
        "certifications",
        "projects",
    } <= kinds

    assert [experience.start_line for experience in segmentation.experiences] == [
        10,
        26,
        41,
        50,
        65,
        73,
        97,
    ]


def test_fallback_handles_work_history_alias():
    cv_text = (FIXTURES / "cv_alex_doe.txt").read_text(encoding="utf-8")

    segmentation = build_fallback_segmentation(cv_text)

    assert [
        (experience.start_line, experience.end_line)
        for experience in segmentation.experiences
    ] == [(6, 10), (11, 12)]
    assert validate_segmentation(
        segmentation,
        len(cv_text.splitlines()),
    ) == []


def test_fallback_ignores_dated_description_lines():
    cv_text = """NAME
WORK EXPERIENCE
Acme | Engineer Jan 2020 - Present
- Built things
Consistently exceeded expectations (2020-2024).
Beta | Engineer Jan 2018 - Dec 2019
- Built other things
SKILLS
- Python
"""

    segmentation = build_fallback_segmentation(cv_text)

    assert [
        (experience.start_line, experience.end_line)
        for experience in segmentation.experiences
    ] == [(3, 5), (6, 7)]


def test_fallback_handles_work_experience_and_touching_date_ranges():
    cv_text = """MUHAMMAD SYARIF ABDULLAH
SUMMARY
Software Engineer
WORK EXPERIENCE
Hijra Bank | Software Engineer Jan 2022 - Present | Jakarta
- Built mobile features
PT. Dans Multi Pro | Developer Jan 2021 - Jan 2022 | Jakarta
- Built web features
PT. Trees Solutions | Consultant Nov 2019 - Jan 2021 | Jakarta
- Built HR features
PROJECT EXPERIENCE
PIN Offline | Developer Oct 2023 - Oct 2024
- Built an offline app
SKILLS
- React Native
EDUCATION
BINUS University | 2015-2019
"""

    segmentation = build_fallback_segmentation(cv_text)

    assert [section.kind for section in segmentation.sections] == [
        "header",
        "summary",
        "experience",
        "projects",
        "technologies",
        "education",
    ]
    assert [
        (experience.start_line, experience.end_line)
        for experience in segmentation.experiences
    ] == [(5, 6), (7, 8), (9, 10)]
    assert validate_segmentation(
        segmentation,
        len(cv_text.splitlines()),
    ) == []


def test_segmentation_round_trips_json():
    segmentation = load_fixture_segmentation()

    dumped = json.loads(segmentation.model_dump_json())

    assert dumped["sections"][0]["kind"] == "summary"
    assert Segmentation.model_validate(dumped) == segmentation

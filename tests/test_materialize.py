import json
from pathlib import Path

import pytest

import materialize_experiences
from fallback_parsing import (
    extract_date_range,
    split_responsibilities_legacy,
)
from materialize_experiences import (
    extract_entry_technologies,
    is_tech_stack,
    materialize_document,
    resolve_fields,
    split_responsibilities,
)
from schemas.segmentation import ExperienceSpan, Segmentation

FIXTURES = Path(__file__).parent / "fixtures"
CV_FIXTURE = FIXTURES / "cv_normalized_rizaldi-habibie.txt"


def load_segmentation() -> Segmentation:
    return Segmentation.model_validate_json(
        (FIXTURES / "segmentation_current_cv.json").read_text(encoding="utf-8")
    )


def load_document():
    cv_text = CV_FIXTURE.read_text(encoding="utf-8")
    return materialize_document(load_segmentation(), cv_text), cv_text


def test_materializes_all_experiences_in_order():
    document, _cv_text = load_document()

    assert [experience.id for experience in document.experiences] == [
        "pos-malaysia-2024",
        "careem-2025",
        "returnkey-2023",
        "hijra-bank-2022",
        "traveloka-2022",
        "pt-eluon-indonesia-2018",
        "pt-pura-nusapersada-2016",
    ]

    assert [experience.company for experience in document.experiences] == [
        "POS Malaysia",
        "Careem",
        "ReturnKey",
        "Hijra Bank",
        "Traveloka",
        "PT Eluon Indonesia",
        "PT Pura Nusapersada",
    ]


def test_experience_fields_are_deterministic():
    document, _cv_text = load_document()
    pos = document.experiences[0]

    assert pos.title == "Fullstack Software Developer"
    assert pos.start_date == "Nov 2024"
    assert pos.end_date == "Present"
    assert pos.location == "Remote, Indonesia"
    assert pos.field_sources["company"] == "deterministic"
    assert pos.field_sources["title"] == "deterministic"


def test_responsibility_counts_and_ids():
    document, _cv_text = load_document()

    counts = [len(experience.responsibilities) for experience in document.experiences]

    assert counts == [6, 7, 3, 5, 2, 8, 9]
    assert document.experiences[0].responsibilities[0].id == "pos-malaysia-2024-r01"
    assert document.experiences[0].responsibilities[-1].id == "pos-malaysia-2024-r06"


def test_every_evidence_is_an_exact_substring():
    document, cv_text = load_document()

    for experience in document.experiences:
        for responsibility in experience.responsibilities:
            for evidence in responsibility.evidence:
                assert evidence.source == "cv"
                assert evidence.source_file == document.source_file
                assert evidence.original_text in cv_text

    for item in document.education:
        for evidence in item.evidence:
            assert evidence.original_text in cv_text

    for item in document.certifications:
        for evidence in item.evidence:
            assert evidence.original_text in cv_text

    for item in document.projects:
        for evidence in item.evidence:
            assert evidence.original_text in cv_text

    for group in document.technology_groups:
        for evidence in group.evidence:
            assert evidence.original_text in cv_text


def test_technologies_are_extracted_from_tech_stack_line():
    document, _cv_text = load_document()
    pos = document.experiences[0]

    assert pos.technologies == [
        "Java",
        "Go",
        "SpringBoot",
        "Apache Camel",
        "WSO2",
        "Vue.js",
        "AWS",
        "Keycloak",
        "Exo Platform",
        "GitLab",
        "New Relic",
    ]


def test_education_is_materialized():
    document, _cv_text = load_document()

    assert len(document.education) == 1
    education = document.education[0]

    assert education.degree == "B.Sc. Computer Software Engineering"
    assert education.institution == "Diponegoro University"
    assert education.country == "Indonesia"
    assert education.start_year == 2010
    assert education.end_year == 2015


def test_certifications_are_materialized():
    document, _cv_text = load_document()

    assert len(document.certifications) == 1
    certification = document.certifications[0]

    assert certification.issuer == "Oracle Academy"
    assert certification.year == 2015
    assert "Java Programming" in certification.name


def test_projects_are_materialized():
    document, _cv_text = load_document()

    assert [project.name for project in document.projects] == [
        "Building Materials Online Store",
        "Islamic Book Online Store",
    ]
    assert document.projects[0].technologies == [
        "NodeJs",
        "CodeIgniter 2",
        "MySQL",
    ]
    assert document.projects[1].id == "project-islamic-book-online-store"


def test_technology_groups_are_materialized():
    document, _cv_text = load_document()

    labels = [group.label for group in document.technology_groups]

    assert labels == ["Languages", "Technologies", "Others"]
    assert "Java" in document.technologies
    assert "Kubernetes" in document.technologies
    assert len(document.technologies) == len(set(document.technologies))


def test_document_records_path_used():
    document, _cv_text = load_document()

    assert document.path_used == "ai"
    assert document.candidate_name == "Rizaldi Habibie"
    assert document.source_file == "cv_normalized_rizaldi-habibie.txt"


def test_generic_splitter_supports_other_bullets():
    raw_text = """Developer Acme Corp Jan 2020–Present
Remote
Acme Corp is a company
- Built APIs
  across teams.
* Led migrations
• Mentored engineers
Tech stack : Python, Go"""

    blocks, source = split_responsibilities(raw_text)

    assert source == "generic"
    assert [block["description"] for block in blocks] == [
        "Built APIs across teams.",
        "Led migrations",
        "Mentored engineers",
    ]
    assert extract_entry_technologies(raw_text) == ["Python", "Go"]


def test_tech_stack_detection_is_content_based():
    assert is_tech_stack("Tech stack : Java, Go")
    assert is_tech_stack("● Tech stack: Java, Go")
    assert is_tech_stack("Stack - Java, Go")
    assert not is_tech_stack("Built a stack of services")


def test_deterministic_fields_win_over_ai_candidates():
    raw_text = """Developer Acme Corp Jan 2020–Present
Remote
Acme Corp is a company
- Built APIs"""

    span = ExperienceSpan(
        start_line=1,
        end_line=4,
        company="Acme",
        title="Developer",
    )

    fields, sources, _description = resolve_fields(raw_text, span)

    assert fields["company"] == "Acme Corp"
    assert fields["title"] == "Developer"
    assert sources["company"] == "deterministic"


def test_ai_fields_are_used_when_deterministic_parse_fails():
    raw_text = """Developer, Acme Corp, Jan 2020 - Present
Remote
- Built APIs"""

    span = ExperienceSpan(
        start_line=1,
        end_line=3,
        title="Developer",
        company="Acme Corp",
        start_date="Jan 2020",
        end_date="Present",
        location="Remote",
    )

    fields, sources, description = resolve_fields(raw_text, span)

    assert description is None
    assert fields["company"] == "Acme Corp"
    assert fields["title"] == "Developer"
    assert sources["company"] == "ai"
    assert sources["title"] == "ai"


def test_dates_and_location_on_second_header_line():
    raw_text = """Backend Developer, Guestpedia
07/2025 – 08/2026 · Remote
• Built a double-entry accounting system"""

    span = ExperienceSpan(
        start_line=1,
        end_line=3,
        title="Backend Developer",
        company="Guestpedia",
        start_date="07/2025",
        end_date="08/2026",
        location="Remote",
    )

    fields, sources, _description = resolve_fields(raw_text, span)

    assert fields["start_date"] == "07/2025"
    assert fields["end_date"] == "08/2026"
    assert fields["location"] == "Remote"
    assert sources["start_date"] == "deterministic"
    assert sources["end_date"] == "deterministic"
    assert sources["location"] == "deterministic"


def test_location_is_extracted_after_date_on_same_line():
    raw_text = """Hijra Bank | Software Engineer Jan 2022 - Present | Jakarta, Indonesia
• Built onboarding flows"""

    span = ExperienceSpan(
        start_line=1,
        end_line=2,
        title="Software Engineer",
        company="Hijra Bank",
        start_date="Jan 2022",
        end_date="Present",
        location="Jakarta, Indonesia",
    )

    fields, sources, _description = resolve_fields(raw_text, span)

    assert fields["start_date"] == "Jan 2022"
    assert fields["end_date"] == "Present"
    assert fields["location"] == "Jakarta, Indonesia"
    assert sources["location"] == "deterministic"


def test_ai_fields_not_in_text_are_rejected():
    raw_text = """Developer Acme Corp Jan 2020–Present
Remote
Acme Corp is a company
- Built APIs"""

    span = ExperienceSpan(
        start_line=1,
        end_line=4,
        company="Evil Corp",
        title="CEO",
    )

    fields, sources, _description = resolve_fields(raw_text, span)

    assert fields["company"] == "Acme Corp"
    assert fields["title"] == "Developer"
    assert sources["company"] == "deterministic"


def test_materialize_rejects_invalid_segmentation():
    cv_text = "A\nB\nC\n"
    segmentation = Segmentation(
        candidate_name="A",
        experiences=[ExperienceSpan(start_line=1, end_line=999)],
    )

    with pytest.raises(ValueError, match="Invalid segmentation"):
        materialize_document(segmentation, cv_text)


@pytest.mark.parametrize(
    ("header", "start", "end"),
    [
        ("Engineer Acme Jan 2020–Present", "Jan 2020", "Present"),
        ("Engineer Acme 01/2020 – 03/2022", "01/2020", "03/2022"),
        ("Engineer Acme 2020-01 to 2021-03", "2020-01", "2021-03"),
        ("Engineer Acme 2017–2019", "2017", "2019"),
        ("Engineer Acme Sept 2022—Sept 2023", "Sept 2022", "Sept 2023"),
        ("Engineer Acme June 2018 until Current", "June 2018", "Current"),
    ],
)
def test_extract_date_range_supports_multiple_formats(header, start, end):
    assert extract_date_range(header) == (start, end)


def test_legacy_splitter_uses_the_bullet_marker():
    raw_text = "Header\n● First responsibility\ncontinued\n● Tech stack: Java"

    blocks = split_responsibilities_legacy(raw_text)

    assert len(blocks) == 1
    assert blocks[0]["description"] == "First responsibility continued"
    assert blocks[0]["original_text"] == (
        "● First responsibility\ncontinued"
    )


def test_splitter_falls_back_to_legacy_when_generic_finds_nothing(monkeypatch):
    monkeypatch.setattr(
        materialize_experiences,
        "generic_split_responsibilities",
        lambda _raw_text: [],
    )

    blocks, source = materialize_experiences.split_responsibilities(
        "Header\n● Only legacy bullet"
    )

    assert source == "legacy"
    assert len(blocks) == 1


def test_document_serializes_to_json():
    document, _cv_text = load_document()

    dumped = json.loads(document.model_dump_json())

    assert dumped["experiences"][0]["id"] == "pos-malaysia-2024"
    assert dumped["sections"][0]["kind"] == "summary"

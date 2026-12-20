from pathlib import Path

import pytest

from build_knowledge_base import (
    build_knowledge_base,
    load_parsed_document,
    load_semantics,
)
from materialize_experiences import materialize_document
from schemas.segmentation import (
    Segmentation,
    validate_segmentation,
)
from validate_knowledge_base import validate_knowledge_base

FIXTURES = Path(__file__).parent / "fixtures"
SOURCE_FILE = "cv_second_layout.txt"


@pytest.fixture
def cv_text() -> str:
    return (FIXTURES / "cv_second_layout.txt").read_text(encoding="utf-8")


@pytest.fixture
def segmentation() -> Segmentation:
    return Segmentation.model_validate_json(
        (FIXTURES / "segmentation_second_layout.json").read_text(
            encoding="utf-8"
        )
    )


@pytest.fixture
def document(segmentation, cv_text):
    return materialize_document(segmentation, cv_text)


@pytest.fixture
def semantics():
    records, _warnings = load_semantics(
        FIXTURES / "semantics_second_layout.json"
    )
    return records


@pytest.fixture
def knowledge_base(document, semantics, cv_text):
    return build_knowledge_base(document, semantics, cv_text)


def test_second_layout_segmentation_is_valid(segmentation, cv_text):
    errors = validate_segmentation(segmentation, len(cv_text.splitlines()))

    assert errors == []
    assert segmentation.path_used == "ai"
    assert segmentation.candidate_name == "Jordan Lee"
    assert [section.kind for section in segmentation.sections] == [
        "summary",
        "experience",
        "education",
        "certifications",
        "projects",
        "technologies",
    ]
    assert [
        (span.start_line, span.end_line) for span in segmentation.experiences
    ] == [(6, 11), (12, 15), (16, 17)]
    assert segmentation.sections[-1].end_line == 28
    assert any("trailing" in warning for warning in segmentation.warnings)


def test_second_layout_materializes_fields(document, cv_text):
    assert document.source_file == SOURCE_FILE
    assert document.candidate_name == "Jordan Lee"
    assert document.path_used == "ai"

    assert [experience.id for experience in document.experiences] == [
        "northwind-systems-2021",
        "contoso-cloud-2018",
        "fabrikam-data-2016",
    ]

    northwind, contoso, fabrikam = document.experiences

    assert northwind.title == "Staff Software Engineer"
    assert northwind.company == "Northwind Systems"
    assert northwind.start_date == "01/2021"
    assert northwind.end_date == "03/2024"
    assert northwind.location == "Seattle, WA"
    assert northwind.company_description == (
        "Northwind Systems is an observability platform company"
    )
    assert northwind.field_sources == {
        "start_date": "deterministic",
        "end_date": "deterministic",
        "location": "deterministic",
        "title": "deterministic",
        "company": "deterministic",
        "responsibilities": "generic",
    }
    assert [item.description for item in northwind.responsibilities] == [
        "Designed a multi-tenant metrics pipeline handling 2M events per minute.",
        "Led a team of four engineers and mentored two interns.",
        "Reduced infrastructure cost by 18% through workload consolidation.",
    ]
    assert northwind.responsibilities[0].id == "northwind-systems-2021-r01"

    assert contoso.company == "Contoso Cloud"
    assert contoso.title == "Senior Software Engineer"
    assert contoso.location == "Remote"
    assert contoso.field_sources["company"] == "ai"
    assert contoso.field_sources["title"] == "ai"
    assert contoso.field_sources["location"] == "deterministic"

    assert fabrikam.company == "Fabrikam Data"
    assert fabrikam.title == "Software Engineer"
    assert fabrikam.location is None
    assert fabrikam.field_sources["company"] == "ai"
    assert fabrikam.field_sources["title"] == "ai"
    assert fabrikam.field_sources["location"] == "missing"

    assert len(document.education) == 1
    assert document.education[0].degree == "B.Eng. Computer Engineering"
    assert document.education[0].institution == "State University"
    assert document.education[0].start_year == 2012
    assert document.education[0].end_year == 2016

    assert len(document.certifications) == 1
    assert document.certifications[0].name == (
        "Certified Kubernetes Administrator"
    )
    assert document.certifications[0].issuer == "CNCF"
    assert document.certifications[0].year == 2023

    assert len(document.projects) == 1
    assert document.projects[0].name == "Developer Portal"
    assert document.projects[0].description == (
        "Built a Backstage plugin for service ownership."
    )

    assert [group.label for group in document.technology_groups] == [
        "Languages",
        "Platforms",
        "Tools",
    ]
    assert document.technologies == [
        "Go",
        "Python",
        "TypeScript",
        "Kubernetes",
        "AWS",
        "PostgreSQL",
        "Terraform",
        "GitHub Actions",
        "Grafana",
    ]

    for experience in document.experiences:
        for responsibility in experience.responsibilities:
            for evidence in responsibility.evidence:
                assert evidence.original_text in cv_text

    for item in document.education + document.certifications:
        for evidence in item.evidence:
            assert evidence.original_text in cv_text

    for project in document.projects:
        for evidence in project.evidence:
            assert evidence.original_text in cv_text

    for group in document.technology_groups:
        for evidence in group.evidence:
            assert evidence.original_text in cv_text


def test_saved_parsed_fixture_matches_materialization(document):
    saved = load_parsed_document(FIXTURES / "parsed_second_layout.json")

    assert saved.model_dump() == document.model_dump()


def test_second_layout_assembles_and_validates(
    knowledge_base,
    document,
    cv_text,
):
    errors = validate_knowledge_base(
        knowledge_base,
        cv_text,
        SOURCE_FILE,
        document,
    )

    assert errors == []

    profile = knowledge_base.profile

    assert profile.name == "Jordan Lee"
    assert profile.professional_summary == (
        "Software engineer with 7 years of experience designing distributed "
        "systems and developer platforms."
    )
    assert profile.headline == profile.professional_summary
    assert profile.years_of_experience == 7
    assert profile.primary_focus == []
    assert profile.preferred_roles == []

    assert [len(item.responsibilities) for item in knowledge_base.experiences] == [
        3,
        2,
        1,
    ]
    assert knowledge_base.experiences[1].technologies == ["Kubernetes"]
    assert [item.description for item in knowledge_base.achievements] == [
        "Reduced infrastructure cost by 18%",
        "Platform used by 40 teams",
        "Migrated 120 services",
    ]
    assert len(knowledge_base.skills) == 12
    assert len(knowledge_base.themes) == 9
    assert len(knowledge_base.projects) == 1
    assert knowledge_base.certifications[0].issuer == "CNCF"
    assert knowledge_base.warnings == [
        "extended trailing 'Technologies' end_line 27 -> 28"
    ]

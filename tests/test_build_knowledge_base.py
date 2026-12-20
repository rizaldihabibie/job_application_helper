import json
from pathlib import Path

import pytest

from build_knowledge_base import (
    build_knowledge_base,
    headline_from_summary,
    load_parsed_document,
    load_semantics,
    years_from_summary,
)
from normalize_semantics import create_statistics, normalize_item
from schemas.career import CareerKnowledgeBase
from schemas.semantic import SemanticExtraction, coerce_achievement_list

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def cv_text() -> str:
    return (FIXTURES / "cv_alex_doe.txt").read_text(encoding="utf-8")


@pytest.fixture
def document():
    return load_parsed_document(FIXTURES / "parsed_alex_doe.json")


@pytest.fixture
def semantics():
    records, _warnings = load_semantics(FIXTURES / "semantics_alex_doe.json")
    return records


@pytest.fixture
def knowledge_base(document, semantics, cv_text):
    return build_knowledge_base(document, semantics, cv_text)


def test_profile_is_verbatim_from_summary(knowledge_base):
    profile = knowledge_base.profile

    assert profile.name == "Alex Doe"
    assert profile.professional_summary == (
        "Backend engineer with 5 years of experience building reliable APIs."
    )
    assert profile.headline == profile.professional_summary
    assert profile.years_of_experience == 5
    assert profile.primary_focus == []
    assert profile.preferred_roles == []


def test_experiences_are_assembled_in_order(knowledge_base):
    experiences = knowledge_base.experiences

    assert [item.id for item in experiences] == [
        "acme-corp-2020",
        "beta-ltd-2017",
    ]
    assert [item.company for item in experiences] == ["Acme Corp", "Beta Ltd"]
    assert [len(item.responsibilities) for item in experiences] == [2, 1]
    assert experiences[0].start_date == "Jan 2020"
    assert experiences[0].end_date == "Present"
    assert experiences[1].start_date == "2017"
    assert experiences[1].end_date == "2019"


def test_responsibilities_carry_semantics(knowledge_base):
    acme, beta = knowledge_base.experiences

    assert acme.responsibilities[0].skills == [
        "API Development",
        "Backend Development",
    ]
    assert acme.responsibilities[0].technologies == ["FastAPI", "Python"]
    assert acme.responsibilities[0].themes == ["Backend Development"]
    assert acme.responsibilities[0].achievements == [
        "Improved API latency by 20%"
    ]
    assert acme.responsibilities[1].skills == ["System Modernization"]
    assert acme.responsibilities[1].technologies == ["Go"]
    assert acme.responsibilities[1].themes == [
        "System Modernization",
        "Backend Development",
    ]
    assert acme.responsibilities[1].achievements == []
    assert beta.responsibilities[0].achievements == [
        "Reduced deploy time by 30%"
    ]


def test_technologies_are_rolled_up_and_deduped(knowledge_base):
    acme, beta = knowledge_base.experiences

    assert acme.technologies == ["FastAPI", "Python", "Go"]
    assert beta.technologies == ["Django"]


def test_skills_are_rolled_up_with_merged_evidence(knowledge_base):
    skills = {skill.name: skill for skill in knowledge_base.skills}

    assert list(skills) == [
        "API Development",
        "Backend Development",
        "System Modernization",
    ]

    backend = skills["Backend Development"]

    assert backend.id == "skill-backend-development"
    assert len(backend.evidence) == 2
    assert {item.original_text for item in backend.evidence} == {
        "- Built APIs with Python and FastAPI.",
        "- Maintained a Django monolith.",
    }


def test_themes_are_rolled_up_with_merged_evidence(knowledge_base):
    themes = {theme.name: theme for theme in knowledge_base.themes}

    assert list(themes) == [
        "Backend Development",
        "System Modernization",
        "Production Reliability",
    ]

    backend = themes["Backend Development"]

    assert backend.id == "theme-backend-development"
    assert backend.description == "Backend Development"
    assert len(backend.evidence) == 2


def test_achievements_are_rolled_up(knowledge_base):
    achievements = knowledge_base.achievements

    assert len(achievements) == 2
    assert [item.id for item in achievements] == [
        "acme-corp-2020-a01",
        "beta-ltd-2017-a01",
    ]
    assert achievements[0].experience_id == "acme-corp-2020"
    assert achievements[0].source_responsibility_id == "acme-corp-2020-r01"
    assert achievements[0].skills == [
        "API Development",
        "Backend Development",
    ]
    assert achievements[1].source_responsibility_id == "beta-ltd-2017-r01"


def test_education_certifications_and_projects(knowledge_base):
    assert len(knowledge_base.education) == 1
    assert knowledge_base.education[0].degree == "B.Sc. Computer Science"
    assert knowledge_base.education[0].institution == "Example University"
    assert knowledge_base.education[0].start_year == 2013
    assert knowledge_base.education[0].end_year == 2017

    assert len(knowledge_base.certifications) == 1
    assert knowledge_base.certifications[0].issuer == "Amazon"
    assert knowledge_base.certifications[0].year == 2021

    assert len(knowledge_base.projects) == 1
    assert knowledge_base.projects[0].id == "project-internal-dashboard"
    assert knowledge_base.projects[0].technologies == ["React"]


def test_experience_header_is_evidence(knowledge_base):
    acme, beta = knowledge_base.experiences

    assert acme.evidence[0].original_text == (
        "Senior Backend Engineer Acme Corp Jan 2020–Present"
    )
    assert beta.evidence[0].original_text == "Backend Engineer Beta Ltd 2017–2019"


def test_every_evidence_is_an_exact_substring(knowledge_base, cv_text):
    for experience in knowledge_base.experiences:
        for evidence in experience.evidence:
            assert evidence.original_text in cv_text

        for responsibility in experience.responsibilities:
            for evidence in responsibility.evidence:
                assert evidence.original_text in cv_text

    for skill in knowledge_base.skills:
        for evidence in skill.evidence:
            assert evidence.original_text in cv_text

    for theme in knowledge_base.themes:
        for evidence in theme.evidence:
            assert evidence.original_text in cv_text

    for achievement in knowledge_base.achievements:
        for evidence in achievement.evidence:
            assert evidence.original_text in cv_text

    for item in knowledge_base.projects:
        for evidence in item.evidence:
            assert evidence.original_text in cv_text


def test_missing_semantics_warns_and_never_invents(document, semantics, cv_text):
    del semantics["beta-ltd-2017:Maintained a Django monolith."]

    knowledge_base = build_knowledge_base(document, semantics, cv_text)
    beta = knowledge_base.experiences[1]

    assert any(
        "No semantics for beta-ltd-2017-r01" in warning
        for warning in knowledge_base.warnings
    )
    assert beta.responsibilities[0].skills == []
    assert beta.responsibilities[0].achievements == []
    assert beta.technologies == []
    assert len(knowledge_base.achievements) == 1


def test_assembly_is_deterministic(document, semantics, cv_text):
    first = build_knowledge_base(document, semantics, cv_text)
    second = build_knowledge_base(document, semantics, cv_text)

    assert first.model_dump_json() == second.model_dump_json()


def test_knowledge_base_round_trips(knowledge_base):
    dumped = knowledge_base.model_dump_json()
    restored = CareerKnowledgeBase.model_validate_json(dumped)

    assert restored == knowledge_base
    assert restored.source_file == "cv_normalized_alex-doe.txt"
    assert restored.warnings == []


def test_profile_integrity_name_is_not_a_placeholder(knowledge_base):
    assert knowledge_base.profile.name != "John Doe"


def test_summary_helpers():
    assert headline_from_summary("One sentence. Two sentences.") == "One sentence."
    assert headline_from_summary("One sentence") == "One sentence"
    assert headline_from_summary("") == ""
    assert years_from_summary("9+ years of experience") == 9
    assert years_from_summary("5 years") == 5
    assert years_from_summary("no experience number") is None


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, []),
        ("", []),
        (" One achievement ", ["One achievement"]),
        (["A", "A", "", "B"], ["A", "B"]),
        ([1, "A", None], ["A"]),
        ({"achievement": "A"}, []),
    ],
)
def test_coerce_achievement_list(value, expected):
    assert coerce_achievement_list(value) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, []),
        ("A single string", ["A single string"]),
        (["A", "A", "", "B"], ["A", "B"]),
    ],
)
def test_semantic_schema_coerces_legacy_achievements(value, expected):
    semantics = SemanticExtraction.model_validate({"achievement": value})

    assert semantics.achievement == expected


@pytest.mark.parametrize(
    ("value", "counter_key"),
    [
        (None, "NoneType"),
        ("A single string", "str"),
    ],
)
def test_normalize_semantics_coerces_achievement(value, counter_key):
    statistics = create_statistics()
    item = {
        "semantics": {
            "skills": [],
            "technologies": [],
            "achievement": value,
            "themes": [],
        }
    }

    normalized = normalize_item(item, statistics)

    assert normalized["semantics"]["achievement"] == (
        [] if value is None else ["A single string"]
    )
    assert statistics["achievement_coercions"][counter_key] == 1


def test_prompt_contract_uses_list_achievements():
    prompt = (FIXTURES.parent.parent / "prompts" / "extract_semantics.md").read_text(
        encoding="utf-8"
    )

    assert '"achievement": []' in prompt
    assert '"achievement": null' not in prompt


def test_missing_input_files_raise(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_parsed_document(tmp_path / "missing.json")

    with pytest.raises(FileNotFoundError):
        load_semantics(tmp_path / "missing.json")


def test_semantics_file_must_be_an_array(tmp_path):
    path = tmp_path / "semantics.json"
    path.write_text(json.dumps({"not": "an array"}), encoding="utf-8")

    with pytest.raises(ValueError, match="JSON array"):
        load_semantics(path)


def test_duplicate_semantics_are_ignored(tmp_path):
    record = {
        "key": "acme-corp-2020:Built APIs with Python and FastAPI.",
        "experience_id": "acme-corp-2020",
        "company": "Acme Corp",
        "title": "Senior Backend Engineer",
        "responsibility": {
            "description": "Built APIs with Python and FastAPI.",
            "evidence": [],
        },
        "semantics": {
            "skills": [],
            "technologies": [],
            "achievement": [],
            "themes": [],
        },
    }
    path = tmp_path / "semantics.json"
    path.write_text(json.dumps([record, record]), encoding="utf-8")

    records, warnings = load_semantics(path)

    assert len(records) == 1
    assert warnings == [
        "Duplicate semantic record ignored: "
        "acme-corp-2020:Built APIs with Python and FastAPI."
    ]

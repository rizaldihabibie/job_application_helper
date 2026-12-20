import json
from pathlib import Path

import pytest

from schemas.career import CareerKnowledgeBase
from schemas.evidence import Evidence
from schemas.semantic import SemanticExtraction, SemanticExtractionRecord

FIXTURES = Path(__file__).parent / "fixtures"


def load_kb() -> dict:
    return json.loads((FIXTURES / "kb_minimal.json").read_text(encoding="utf-8"))


def test_minimal_kb_round_trips():
    kb = CareerKnowledgeBase.model_validate(load_kb())

    dumped = kb.model_dump(mode="json")

    assert dumped["profile"]["name"] == "Rizaldi Habibie"
    assert dumped["experiences"][0]["id"] == "pos-malaysia-2024"
    assert CareerKnowledgeBase.model_validate(dumped) == kb


def test_evidence_section_is_optional():
    evidence = Evidence(
        source="cv",
        source_file="cv_normalized_rizaldi-habibie.txt",
        original_text="Some text.",
    )

    assert evidence.section is None


def test_responsibility_without_evidence_is_structurally_valid():
    data = load_kb()
    data["experiences"][0]["responsibilities"][0]["evidence"] = []

    kb = CareerKnowledgeBase.model_validate(data)

    assert kb.experiences[0].responsibilities[0].evidence == []


def test_achievement_tracks_source_responsibility():
    kb = CareerKnowledgeBase.model_validate(load_kb())

    achievement = kb.achievements[0]

    assert achievement.source_responsibility_id == "pos-malaysia-2024-r01"


def test_themes_field_is_named_themes():
    kb = CareerKnowledgeBase.model_validate(load_kb())

    assert kb.themes[0].id == "theme-enterprise-integration"
    assert "career_themes" not in kb.model_dump()


def test_semantic_extraction_uses_list_achievements():
    semantics = SemanticExtraction.model_validate(
        {
            "skills": ["System Integration"],
            "technologies": ["Apache Camel"],
            "achievement": ["Improved onboarding success rates by 25%."],
            "themes": ["Enterprise Integration"],
        }
    )

    assert semantics.achievement == ["Improved onboarding success rates by 25%."]


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, []),
        ("a single string", ["a single string"]),
    ],
)
def test_semantic_extraction_coerces_non_list_achievement(value, expected):
    semantics = SemanticExtraction.model_validate({"achievement": value})

    assert semantics.achievement == expected


def test_semantic_extraction_record_round_trips():
    record = SemanticExtractionRecord.model_validate(
        {
            "key": "pos-malaysia-2024-r01:Maintained integration services.",
            "experience_id": "pos-malaysia-2024",
            "company": "POS Malaysia",
            "title": "Fullstack Software Developer",
            "responsibility": {
                "description": "Maintained integration services.",
                "evidence": [
                    {
                        "source": "cv",
                        "source_file": "cv_normalized_rizaldi-habibie.txt",
                        "original_text": "Maintained integration services.",
                    }
                ],
            },
            "semantics": {
                "skills": [],
                "technologies": [],
                "achievement": [],
                "themes": [],
            },
        }
    )

    assert record.semantics.achievement == []
    assert record.responsibility.evidence[0].source_file == (
        "cv_normalized_rizaldi-habibie.txt"
    )

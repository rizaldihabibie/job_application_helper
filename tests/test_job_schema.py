import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from schemas.evidence import Evidence
from schemas.job import (
    Importance,
    Requirement,
    RequirementCategory,
    RequirementDraft,
    RequirementSet,
    RequirementSetDraft,
)

FIXTURES = Path(__file__).parent / "fixtures" / "jobs"


def load(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def requirement_payload() -> dict:
    return load("requirement_set_sample.json")["requirements"][0]


def test_requirement_category_values():
    assert {item.value for item in RequirementCategory} == {
        "skill",
        "experience",
        "domain",
        "education",
        "certification",
        "soft",
        "other",
    }


def test_importance_values():
    assert {item.value for item in Importance} == {
        "must_have",
        "nice_to_have",
        "unspecified",
    }


def test_requirement_round_trips():
    requirement = Requirement.model_validate(requirement_payload())

    assert requirement.id == "req-centralized-auth-oauth2"
    assert requirement.category is RequirementCategory.DOMAIN
    assert requirement.importance is Importance.MUST_HAVE
    assert requirement.evidence[0] == Evidence(
        source="jd",
        source_file="senior-backend-engineer.txt",
        section="Requirements",
        original_text=(
            "Experience implementing centralized authentication and "
            "authorization (OAuth2/OIDC)"
        ),
    )
    assert Requirement.model_validate(
        requirement.model_dump(mode="json")
    ) == requirement


def test_requirement_set_round_trips():
    requirement_set = RequirementSet.model_validate(
        load("requirement_set_sample.json")
    )

    assert requirement_set.source_file == "senior-backend-engineer.txt"
    assert requirement_set.requirements[0].id == "req-centralized-auth-oauth2"
    assert RequirementSet.model_validate(
        requirement_set.model_dump(mode="json")
    ) == requirement_set


def test_draft_has_no_id_field():
    draft = RequirementSetDraft.model_validate(
        {
            "job_title": "Senior Backend Engineer",
            "requirements": [
                {
                    "text": "Experience with Go.",
                    "category": "skill",
                    "importance": "nice_to_have",
                }
            ],
        }
    )

    assert "id" not in draft.requirements[0].model_dump()
    assert isinstance(draft.requirements[0], RequirementDraft)


def test_requirement_requires_category():
    payload = requirement_payload()
    payload.pop("category")

    with pytest.raises(ValidationError):
        Requirement.model_validate(payload)


def test_requirement_requires_importance():
    payload = requirement_payload()
    payload.pop("importance")

    with pytest.raises(ValidationError):
        Requirement.model_validate(payload)


def test_invalid_category_is_rejected():
    payload = requirement_payload()
    payload["category"] = "programming"

    with pytest.raises(ValidationError):
        Requirement.model_validate(payload)


def test_invalid_importance_is_rejected():
    payload = requirement_payload()
    payload["importance"] = "critical"

    with pytest.raises(ValidationError):
        Requirement.model_validate(payload)


def test_requirement_id_format_is_enforced():
    payload = requirement_payload()
    payload["id"] = "centralized auth"

    with pytest.raises(ValidationError):
        Requirement.model_validate(payload)


def test_empty_requirement_text_is_rejected():
    payload = requirement_payload()
    payload["text"] = ""

    with pytest.raises(ValidationError):
        Requirement.model_validate(payload)

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from schemas.match import (
    AssessmentBatchDraft,
    AssessmentSet,
    Confidence,
    MatchReport,
    MatchStatus,
    MatchedNode,
    NodeType,
    RequirementAssessment,
    ScoreBreakdown,
)

FIXTURES = Path(__file__).parent / "fixtures" / "jobs"


def load(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def assessment_payload() -> dict:
    return load("match_report_sample.json")["assessments"][0]


def score_payload() -> dict:
    return load("match_report_sample.json")["score"]


def test_match_status_values():
    assert {item.value for item in MatchStatus} == {
        "met",
        "partially_met",
        "not_met",
        "unknown",
    }


def test_confidence_values():
    assert {item.value for item in Confidence} == {"high", "medium", "low"}


def test_node_type_vocabulary():
    assert {item.value for item in NodeType} == {
        "experience",
        "responsibility",
        "skill",
        "technology",
        "achievement",
        "education",
        "certification",
        "theme",
    }


def test_assessment_round_trips():
    assessment = RequirementAssessment.model_validate(assessment_payload())

    assert assessment.status is MatchStatus.MET
    assert assessment.confidence is Confidence.HIGH
    assert assessment.matched_nodes[0].node_type is NodeType.RESPONSIBILITY
    assert assessment.matched_nodes[0].node_id == "pos-malaysia-2024-r04"
    assert RequirementAssessment.model_validate(
        assessment.model_dump(mode="json")
    ) == assessment


def test_supporting_text_defaults_to_empty_for_model_output():
    payload = assessment_payload()
    payload["matched_nodes"][0].pop("supporting_text")

    assessment = RequirementAssessment.model_validate(payload)

    assert assessment.matched_nodes[0].supporting_text == ""


def test_matched_node_requires_node_id():
    with pytest.raises(ValidationError):
        MatchedNode(node_type="skill", node_id="")


def test_invalid_status_is_rejected():
    payload = assessment_payload()
    payload["status"] = "fully_met"

    with pytest.raises(ValidationError):
        RequirementAssessment.model_validate(payload)


def test_invalid_confidence_is_rejected():
    payload = assessment_payload()
    payload["confidence"] = "certain"

    with pytest.raises(ValidationError):
        RequirementAssessment.model_validate(payload)


def test_invalid_node_type_is_rejected():
    payload = assessment_payload()
    payload["matched_nodes"][0]["node_type"] = "project"

    with pytest.raises(ValidationError):
        RequirementAssessment.model_validate(payload)


def test_confidence_is_required():
    payload = assessment_payload()
    payload.pop("confidence")

    with pytest.raises(ValidationError):
        RequirementAssessment.model_validate(payload)


def test_reasoning_is_required():
    payload = assessment_payload()
    payload["reasoning"] = ""

    with pytest.raises(ValidationError):
        RequirementAssessment.model_validate(payload)


def test_score_breakdown_allows_null_overall():
    payload = score_payload()
    payload["overall"] = None
    payload["raw_overall"] = None
    payload["band"] = None
    payload["must_have_coverage"] = None

    score = ScoreBreakdown.model_validate(payload)

    assert score.overall is None
    assert score.band is None
    assert score.must_have_coverage is None


def test_match_report_round_trips():
    report = MatchReport.model_validate(load("match_report_sample.json"))

    assert report.score.band == "strong"
    assert report.assessments[0].requirement_id == "req-centralized-auth-oauth2"
    assert "model_config" in report.model_dump(mode="json")
    assert MatchReport.model_validate(
        report.model_dump(mode="json")
    ) == report


def test_match_report_requires_generated_at():
    payload = load("match_report_sample.json")
    payload.pop("generated_at")

    with pytest.raises(ValidationError):
        MatchReport.model_validate(payload)


def test_assessment_batch_draft_parses_model_output():
    draft = AssessmentBatchDraft(assessments=[assessment_payload()])

    assert draft.assessments[0].requirement_id == (
        "req-centralized-auth-oauth2"
    )
    assert draft.assessments[0].matched_nodes[0].supporting_text


def test_assessment_set_round_trips():
    payload = {
        "candidate": "rizaldi-habibie",
        "job": "senior-backend-engineer",
        "requirements_file": "requirements.json",
        "kb_file": "career_knowledge_base.json",
        "requirements_sha256": "a" * 64,
        "kb_sha256": "b" * 64,
        "resolved_model": {"model": "qwen3:8b"},
        "assessments": [assessment_payload()],
    }

    assessment_set = AssessmentSet.model_validate(payload)

    assert assessment_set.assessments[0].status is MatchStatus.MET
    assert AssessmentSet.model_validate(
        assessment_set.model_dump(mode="json")
    ) == assessment_set

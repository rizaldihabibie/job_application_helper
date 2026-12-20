import json
import sys
from pathlib import Path

import pytest

import config
import score_match
from schemas.job import Importance, Requirement, RequirementSet
from schemas.match import (
    AssessmentSet,
    Confidence,
    MatchStatus,
    MatchedNode,
    NodeType,
    RequirementAssessment,
)
from score_match import (
    band_for,
    coverage_for,
    score_assessments,
    weight_for,
)


def make_requirements(specs) -> RequirementSet:
    return RequirementSet(
        job_title="Backend Engineer",
        company="Acme",
        source_file="job.txt",
        requirements=[
            Requirement(
                id=requirement_id,
                text=f"Requirement {requirement_id}.",
                category=category,
                importance=importance,
            )
            for requirement_id, category, importance in specs
        ],
    )


def make_assessment(
    requirement_id: str,
    status: MatchStatus,
) -> RequirementAssessment:
    matched_nodes: list[MatchedNode] = []

    if status in (MatchStatus.MET, MatchStatus.PARTIALLY_MET):
        matched_nodes = [
            MatchedNode(
                node_type=NodeType.SKILL,
                node_id="skill-api-design",
            )
        ]

    return RequirementAssessment(
        requirement_id=requirement_id,
        status=status,
        confidence=Confidence.HIGH,
        matched_nodes=matched_nodes,
        reasoning="Grounded in the cited evidence.",
    )


def test_coverage_lookup():
    scoring = config.resolve_scoring_config()

    assert coverage_for(MatchStatus.MET, scoring) == 1.0
    assert coverage_for(MatchStatus.PARTIALLY_MET, scoring) == 0.5
    assert coverage_for(MatchStatus.NOT_MET, scoring) == 0.0
    assert coverage_for(MatchStatus.UNKNOWN, scoring) is None


def test_weight_lookup():
    scoring = config.resolve_scoring_config()

    assert weight_for(Importance.MUST_HAVE, scoring) == 3.0
    assert weight_for(Importance.UNSPECIFIED, scoring) == 2.0
    assert weight_for(Importance.NICE_TO_HAVE, scoring) == 1.0


def test_overall_score_mixed_statuses():
    requirements = make_requirements(
        [
            ("req-a", "skill", "must_have"),
            ("req-b", "skill", "must_have"),
            ("req-c", "skill", "nice_to_have"),
        ]
    )
    assessments = [
        make_assessment("req-a", MatchStatus.MET),
        make_assessment("req-b", MatchStatus.NOT_MET),
        make_assessment("req-c", MatchStatus.PARTIALLY_MET),
    ]

    breakdown = score_assessments(requirements, assessments)

    assert breakdown.raw_overall == 50.0
    assert breakdown.overall == 50.0
    assert breakdown.band == "moderate"
    assert breakdown.gated is False
    assert breakdown.must_have_coverage == 0.5


def test_all_unknown_yields_null_score():
    requirements = make_requirements(
        [("req-a", "skill", "must_have"), ("req-b", "skill", "nice_to_have")]
    )
    assessments = [
        make_assessment("req-a", MatchStatus.UNKNOWN),
        make_assessment("req-b", MatchStatus.UNKNOWN),
    ]

    breakdown = score_assessments(requirements, assessments)

    assert breakdown.overall is None
    assert breakdown.raw_overall is None
    assert breakdown.band is None
    assert breakdown.gated is False
    assert breakdown.must_have_coverage == 0.0
    assert breakdown.by_category == {}
    assert breakdown.by_importance == {}


def test_no_requirements_yields_null_score():
    requirements = make_requirements([])

    breakdown = score_assessments(requirements, [])

    assert breakdown.overall is None
    assert breakdown.raw_overall is None
    assert breakdown.must_have_coverage is None
    assert breakdown.contributions == []


def test_gate_caps_score():
    specs = [("req-m1", "skill", "must_have"), ("req-m2", "skill", "must_have")]
    specs += [
        (f"req-n{index}", "skill", "nice_to_have") for index in range(10)
    ]
    requirements = make_requirements(specs)
    assessments = [
        make_assessment("req-m1", MatchStatus.NOT_MET),
        make_assessment("req-m2", MatchStatus.NOT_MET),
    ]
    assessments += [
        make_assessment(f"req-n{index}", MatchStatus.MET) for index in range(10)
    ]

    breakdown = score_assessments(requirements, assessments)

    assert breakdown.raw_overall == 62.5
    assert breakdown.overall == 49.0
    assert breakdown.gated is True
    assert breakdown.band == "weak"
    assert breakdown.gate_threshold == 0.5
    assert breakdown.gate_cap == 49.0


def test_no_must_haves_never_gates():
    requirements = make_requirements([("req-a", "skill", "nice_to_have")])
    assessments = [make_assessment("req-a", MatchStatus.MET)]

    breakdown = score_assessments(requirements, assessments)

    assert breakdown.overall == 100.0
    assert breakdown.gated is False
    assert breakdown.must_have_coverage is None


def test_band_boundaries():
    cutoffs = config.resolve_scoring_config().band_cutoffs

    assert band_for(None, dict(cutoffs)) is None
    assert band_for(49.0, dict(cutoffs)) == "weak"
    assert band_for(50.0, dict(cutoffs)) == "moderate"
    assert band_for(74.0, dict(cutoffs)) == "moderate"
    assert band_for(75.0, dict(cutoffs)) == "strong"


def test_category_and_importance_subscores():
    requirements = make_requirements(
        [
            ("req-a", "skill", "must_have"),
            ("req-b", "experience", "must_have"),
            ("req-c", "skill", "nice_to_have"),
        ]
    )
    assessments = [
        make_assessment("req-a", MatchStatus.MET),
        make_assessment("req-b", MatchStatus.NOT_MET),
        make_assessment("req-c", MatchStatus.PARTIALLY_MET),
    ]

    breakdown = score_assessments(requirements, assessments)

    assert breakdown.by_category == {"experience": 0.0, "skill": 87.5}
    assert breakdown.by_importance == {
        "must_have": 50.0,
        "nice_to_have": 50.0,
    }


def test_category_does_not_multiply_the_score():
    skill_requirements = make_requirements(
        [("req-a", "skill", "must_have"), ("req-b", "skill", "nice_to_have")]
    )
    domain_requirements = make_requirements(
        [("req-a", "domain", "must_have"), ("req-b", "other", "nice_to_have")]
    )
    assessments = [
        make_assessment("req-a", MatchStatus.MET),
        make_assessment("req-b", MatchStatus.PARTIALLY_MET),
    ]

    skill_score = score_assessments(skill_requirements, assessments)
    domain_score = score_assessments(domain_requirements, assessments)

    assert skill_score.raw_overall == domain_score.raw_overall
    assert skill_score.overall == domain_score.overall
    assert skill_score.by_category != domain_score.by_category


def test_contributions_reconstruct_raw_overall():
    requirements = make_requirements(
        [
            ("req-a", "skill", "must_have"),
            ("req-b", "domain", "unspecified"),
            ("req-c", "skill", "nice_to_have"),
        ]
    )
    assessments = [
        make_assessment("req-a", MatchStatus.MET),
        make_assessment("req-b", MatchStatus.PARTIALLY_MET),
        make_assessment("req-c", MatchStatus.NOT_MET),
    ]

    breakdown = score_assessments(requirements, assessments)
    scorable = [
        item
        for item in breakdown.contributions
        if item["coverage"] is not None
    ]
    reconstructed = round(
        100
        * sum(item["contribution"] for item in scorable)
        / sum(item["weight"] for item in scorable),
        2,
    )

    assert reconstructed == breakdown.raw_overall


def test_missing_assessment_raises():
    requirements = make_requirements(
        [("req-a", "skill", "must_have"), ("req-b", "skill", "must_have")]
    )

    with pytest.raises(ValueError, match="missing"):
        score_assessments(
            requirements,
            [make_assessment("req-a", MatchStatus.MET)],
        )


def test_extra_assessment_raises():
    requirements = make_requirements([("req-a", "skill", "must_have")])

    with pytest.raises(ValueError, match="extra"):
        score_assessments(
            requirements,
            [
                make_assessment("req-a", MatchStatus.MET),
                make_assessment("req-extra", MatchStatus.MET),
            ],
        )


def test_duplicate_assessment_raises():
    requirements = make_requirements([("req-a", "skill", "must_have")])

    with pytest.raises(ValueError, match="Duplicate"):
        score_assessments(
            requirements,
            [
                make_assessment("req-a", MatchStatus.MET),
                make_assessment("req-a", MatchStatus.NOT_MET),
            ],
        )


def run_cli(monkeypatch, requirements_path, assessments_path, output):
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "score_match.py",
            "--requirements",
            str(requirements_path),
            "--assessments",
            str(assessments_path),
            "--out",
            str(output),
        ],
    )
    score_match.main()


def test_cli_is_byte_identical_on_rerun(tmp_path, monkeypatch):
    requirements = make_requirements(
        [("req-a", "skill", "must_have"), ("req-b", "skill", "nice_to_have")]
    )
    assessments = [
        make_assessment("req-a", MatchStatus.MET),
        make_assessment("req-b", MatchStatus.PARTIALLY_MET),
    ]
    assessment_set = AssessmentSet(
        candidate="rizaldi-habibie",
        job="backend-engineer",
        requirements_file="requirements.json",
        kb_file="kb.json",
        requirements_sha256="a" * 64,
        kb_sha256="b" * 64,
        resolved_model={},
        assessments=assessments,
    )
    requirements_path = tmp_path / "requirements.json"
    requirements_path.write_text(
        json.dumps(requirements.model_dump(mode="json")),
        encoding="utf-8",
    )
    assessments_path = tmp_path / "assessments.json"
    assessments_path.write_text(
        json.dumps(assessment_set.model_dump(mode="json")),
        encoding="utf-8",
    )
    output = tmp_path / "score.json"

    run_cli(monkeypatch, requirements_path, assessments_path, output)
    first = output.read_bytes()
    run_cli(monkeypatch, requirements_path, assessments_path, output)

    assert output.read_bytes() == first

    document = json.loads(first)
    assert document["overall"] == 87.5
    assert document["band"] == "strong"

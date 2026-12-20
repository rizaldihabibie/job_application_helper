import json
from pathlib import Path

import pytest

from kb_index import build_node_index
from resolve_matches import (
    ResolutionError,
    resolve_assessments,
    resolve_node,
    validate_supporting_text,
)
from schemas.career import CareerKnowledgeBase
from schemas.job import Requirement, RequirementSet
from schemas.match import (
    Confidence,
    MatchStatus,
    MatchedNode,
    NodeType,
    RequirementAssessment,
)

FIXTURES = Path(__file__).parent / "fixtures" / "jobs"


@pytest.fixture
def kb() -> CareerKnowledgeBase:
    return CareerKnowledgeBase.model_validate_json(
        (FIXTURES / "kb_min.json").read_text(encoding="utf-8")
    )


@pytest.fixture
def index(kb):
    return build_node_index(kb)


@pytest.fixture
def requirements() -> RequirementSet:
    return RequirementSet(
        job_title="Backend Engineer",
        company="Acme",
        source_file="job.txt",
        requirements=[
            Requirement(
                id="req-api",
                text="API design experience.",
                category="skill",
                importance="must_have",
            ),
            Requirement(
                id="req-k8s",
                text="Kubernetes experience.",
                category="skill",
                importance="nice_to_have",
            ),
        ],
    )


def make_assessment(
    requirement_id: str,
    status: MatchStatus = MatchStatus.MET,
    nodes: list[MatchedNode] | None = None,
) -> RequirementAssessment:
    return RequirementAssessment(
        requirement_id=requirement_id,
        status=status,
        confidence=Confidence.HIGH,
        matched_nodes=nodes or [],
        reasoning="Grounded in the cited evidence.",
    )


def skill_node() -> MatchedNode:
    return MatchedNode(
        node_type=NodeType.SKILL,
        node_id="skill-api-design",
    )


def test_resolve_node_fills_supporting_text(index):
    resolved = resolve_node(index, skill_node())

    assert resolved.supporting_text == (
        "Built payment APIs in Go and cut latency by 30%."
    )


def test_resolve_node_rejects_unknown_id(index):
    node = MatchedNode(node_type=NodeType.SKILL, node_id="skill-missing")

    with pytest.raises(ResolutionError, match="unknown skill id"):
        resolve_node(index, node)


def test_resolve_node_rejects_type_mismatch(index):
    node = MatchedNode(
        node_type=NodeType.EXPERIENCE,
        node_id="skill-api-design",
    )

    with pytest.raises(ResolutionError, match="is a skill node"):
        resolve_node(index, node)


def test_resolve_node_rejects_node_without_evidence():
    payload = json.loads(
        (FIXTURES / "kb_min.json").read_text(encoding="utf-8")
    )
    payload["skills"][0]["evidence"] = []
    kb = CareerKnowledgeBase.model_validate(payload)
    index = build_node_index(kb)

    with pytest.raises(ResolutionError, match="has no KB evidence"):
        resolve_node(index, skill_node())


def test_validate_supporting_text_accepts_wrapped_lines(index):
    entry = index.get(NodeType.SKILL, "skill-api-design")

    validate_supporting_text(
        entry,
        "Built payment APIs in Go\nand cut latency by 30%.",
    )


def test_validate_supporting_text_rejects_altered_text(index):
    entry = index.get(NodeType.SKILL, "skill-api-design")

    with pytest.raises(ResolutionError, match="not a substring"):
        validate_supporting_text(entry, "Built payment APIs in Rust.")


def test_met_requires_matched_nodes(index, requirements):
    assessments = [
        make_assessment("req-api", MatchStatus.MET),
        make_assessment("req-k8s", MatchStatus.UNKNOWN),
    ]

    with pytest.raises(ResolutionError, match="cites no nodes"):
        resolve_assessments(assessments, requirements, index)


def test_partially_met_requires_matched_nodes(index, requirements):
    assessments = [
        make_assessment("req-api", MatchStatus.PARTIALLY_MET),
        make_assessment("req-k8s", MatchStatus.UNKNOWN),
    ]

    with pytest.raises(ResolutionError, match="cites no nodes"):
        resolve_assessments(assessments, requirements, index)


def test_not_met_and_unknown_allow_no_nodes(index, requirements):
    assessments = [
        make_assessment("req-api", MatchStatus.NOT_MET),
        make_assessment("req-k8s", MatchStatus.UNKNOWN),
    ]

    resolved = resolve_assessments(assessments, requirements, index)

    assert [item.status for item in resolved] == [
        MatchStatus.NOT_MET,
        MatchStatus.UNKNOWN,
    ]


def test_missing_assessment_is_rejected(index, requirements):
    assessments = [make_assessment("req-api", nodes=[skill_node()])]

    with pytest.raises(ResolutionError, match="missing assessment"):
        resolve_assessments(assessments, requirements, index)


def test_duplicate_assessment_is_rejected(index, requirements):
    assessments = [
        make_assessment("req-api", nodes=[skill_node()]),
        make_assessment("req-api", nodes=[skill_node()]),
        make_assessment("req-k8s", MatchStatus.UNKNOWN),
    ]

    with pytest.raises(ResolutionError, match="duplicate assessment"):
        resolve_assessments(assessments, requirements, index)


def test_unknown_requirement_id_is_rejected(index, requirements):
    assessments = [
        make_assessment("req-api", nodes=[skill_node()]),
        make_assessment("req-k8s", MatchStatus.UNKNOWN),
        make_assessment("req-other", MatchStatus.UNKNOWN),
    ]

    with pytest.raises(ResolutionError, match="unknown requirement id"):
        resolve_assessments(assessments, requirements, index)


def test_resolve_assessments_preserves_requirement_order(index, requirements):
    assessments = [
        make_assessment("req-k8s", MatchStatus.NOT_MET),
        make_assessment("req-api", nodes=[skill_node()]),
    ]

    resolved = resolve_assessments(assessments, requirements, index)

    assert [item.requirement_id for item in resolved] == [
        "req-api",
        "req-k8s",
    ]
    assert resolved[0].matched_nodes[0].supporting_text

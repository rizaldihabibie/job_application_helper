import json
from pathlib import Path

import pytest

from kb_index import (
    EVIDENCE_PREVIEW_CHARS,
    build_node_index,
    certification_id,
    education_id,
    project_index,
    technology_id,
)
from schemas.career import CareerKnowledgeBase
from schemas.match import NodeType

FIXTURES = Path(__file__).parent / "fixtures" / "jobs"


@pytest.fixture
def kb() -> CareerKnowledgeBase:
    return CareerKnowledgeBase.model_validate_json(
        (FIXTURES / "kb_min.json").read_text(encoding="utf-8")
    )


def test_derived_ids_are_stable():
    assert technology_id("Go") == "technology-go"
    assert technology_id("React Native") == "technology-react-native"
    assert education_id(1) == "education-1"
    assert certification_id(2) == "certification-2"


def test_index_covers_every_citable_type(kb):
    index = build_node_index(kb)

    for node_type in NodeType:
        assert index.entries[node_type], node_type

    assert set(index.entries[NodeType.EXPERIENCE]) == {
        "acme-2020",
        "globex-2022",
    }
    assert set(index.entries[NodeType.RESPONSIBILITY]) == {
        "acme-2020-r01",
        "acme-2020-r02",
        "globex-2022-r01",
    }
    assert set(index.entries[NodeType.SKILL]) == {
        "skill-api-design",
        "skill-onboarding",
    }
    assert set(index.entries[NodeType.TECHNOLOGY]) == {
        "technology-go",
        "technology-kotlin",
        "technology-postgresql",
        "technology-sqlite",
    }
    assert set(index.entries[NodeType.EDUCATION]) == {"education-1"}
    assert set(index.entries[NodeType.CERTIFICATION]) == {"certification-1"}


def test_technology_evidence_prefers_responsibility(kb):
    index = build_node_index(kb)
    entry = index.get(NodeType.TECHNOLOGY, "technology-go")

    assert entry is not None
    assert entry.evidence == (
        "Built payment APIs in Go and cut latency by 30%.",
    )


def test_technology_from_project_is_indexed(kb):
    index = build_node_index(kb)
    entry = index.get(NodeType.TECHNOLOGY, "technology-sqlite")

    assert entry is not None
    assert entry.description == "SQLite"
    assert "ledger" in entry.evidence[0].lower()


def test_education_and_certification_descriptions(kb):
    index = build_node_index(kb)

    education = index.get(NodeType.EDUCATION, "education-1")
    certification = index.get(NodeType.CERTIFICATION, "certification-1")

    assert education is not None
    assert education.description == "BSc Computer Science at Test University"

    assert certification is not None
    assert certification.description == "AWS Certified Developer (Amazon)"


def test_types_by_id_tracks_each_bucket(kb):
    index = build_node_index(kb)

    assert index.types_for("skill-api-design") == frozenset(
        {NodeType.SKILL}
    )
    assert index.types_for("missing") == frozenset()


def test_projection_is_deterministic_and_ordered(kb):
    first = project_index(build_node_index(kb))
    second = project_index(build_node_index(kb))

    assert first == second
    assert list(first) == [node_type.value for node_type in NodeType]
    assert [item["id"] for item in first["skill"]] == [
        "skill-api-design",
        "skill-onboarding",
    ]


def test_projection_previews_long_evidence():
    payload = json.loads(
        (FIXTURES / "kb_min.json").read_text(encoding="utf-8")
    )
    payload["themes"][0]["evidence"][0]["original_text"] = "x " * 200

    kb = CareerKnowledgeBase.model_validate(payload)
    projection = project_index(build_node_index(kb))

    evidence = projection["theme"][0]["evidence"]
    assert len(evidence) <= EVIDENCE_PREVIEW_CHARS
    assert evidence.endswith("...")


def test_duplicate_ids_are_rejected():
    payload = json.loads(
        (FIXTURES / "kb_min.json").read_text(encoding="utf-8")
    )
    payload["skills"].append(dict(payload["skills"][0]))

    kb = CareerKnowledgeBase.model_validate(payload)

    with pytest.raises(ValueError, match="duplicate skill id"):
        build_node_index(kb)

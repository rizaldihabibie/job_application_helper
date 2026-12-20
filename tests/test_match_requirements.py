import json
import sys
from pathlib import Path

import pytest

import config
import match_requirements
from match_requirements import (
    batch_items,
    build_assessment_set,
    kb_hash,
    load_cached,
    main,
    match_assessments,
    requirements_hash,
    write_assessment_set,
)
from resolve_matches import ResolutionError
from schemas.career import CareerKnowledgeBase
from schemas.job import Requirement, RequirementSet
from schemas.match import (
    AssessmentBatchDraft,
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
def requirements() -> RequirementSet:
    return make_requirements("req-api", "req-go", "req-k8s")


def make_requirements(*requirement_ids: str) -> RequirementSet:
    return RequirementSet(
        job_title="Backend Engineer",
        company="Acme",
        source_file="job.txt",
        requirements=[
            Requirement(
                id=requirement_id,
                text=f"Requirement {requirement_id}.",
                category="skill",
                importance="must_have",
            )
            for requirement_id in requirement_ids
        ],
    )


def make_assessment(
    requirement_id: str,
    status: MatchStatus = MatchStatus.MET,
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


def fake_batches(requirements: RequirementSet):
    def fake(prompt, schema, profile, **kwargs):
        return AssessmentBatchDraft(
            assessments=[
                make_assessment(requirement.id)
                for requirement in requirements.requirements
            ]
        )

    return fake


def test_batch_items():
    assert batch_items([1, 2, 3, 4, 5], 2) == [[1, 2], [3, 4], [5]]
    assert batch_items([], 3) == []

    with pytest.raises(ValueError):
        batch_items([1], 0)


def test_match_assessments_batches_preserve_order(
    monkeypatch,
    kb,
    requirements,
):
    prompts: list[str] = []
    drafts = [
        AssessmentBatchDraft(
            assessments=[
                make_assessment("req-api"),
                make_assessment("req-go"),
            ]
        ),
        AssessmentBatchDraft(
            assessments=[make_assessment("req-k8s")]
        ),
    ]

    def fake(prompt, schema, profile, **kwargs):
        prompts.append(prompt)
        return drafts.pop(0)

    monkeypatch.setattr(match_requirements, "call_structured", fake)
    profile = config.resolve_profile("ollama-default")

    result = match_assessments(
        requirements,
        kb,
        profile,
        batch_size=2,
    )

    assert [item.requirement_id for item in result] == [
        "req-api",
        "req-go",
        "req-k8s",
    ]
    assert len(prompts) == 2
    assert "req-k8s" in prompts[1]
    assert "req-k8s" not in prompts[0]
    assert all(item.matched_nodes[0].supporting_text for item in result)


def test_match_assessments_rejects_missing(
    monkeypatch,
    kb,
    requirements,
):
    def fake(prompt, schema, profile, **kwargs):
        return AssessmentBatchDraft(
            assessments=[make_assessment("req-api")]
        )

    monkeypatch.setattr(match_requirements, "call_structured", fake)
    profile = config.resolve_profile("ollama-default")

    with pytest.raises(ResolutionError, match="missing assessment"):
        match_assessments(requirements, kb, profile, batch_size=8)


def test_build_assessment_set_records_metadata(
    monkeypatch,
    kb,
    requirements,
):
    monkeypatch.setattr(
        match_requirements,
        "call_structured",
        fake_batches(requirements),
    )
    profile = config.resolve_profile("ollama-default")

    result = build_assessment_set(
        candidate="rizaldi-habibie",
        job="backend-engineer",
        requirements_file="requirements.json",
        kb_file="kb.json",
        requirement_set=requirements,
        kb=kb,
        profile=profile,
        batch_size=8,
    )

    assert result.requirements_sha256 == requirements_hash(requirements)
    assert result.kb_sha256 == kb_hash(kb)
    assert result.resolved_model["model"] == "qwen3:8b"
    assert len(result.assessments) == 3


def test_load_cached_checks_both_hashes(
    tmp_path,
    monkeypatch,
    kb,
    requirements,
):
    monkeypatch.setattr(
        match_requirements,
        "call_structured",
        fake_batches(requirements),
    )
    profile = config.resolve_profile("ollama-default")
    assessment_set = build_assessment_set(
        candidate="rizaldi-habibie",
        job="backend-engineer",
        requirements_file="requirements.json",
        kb_file="kb.json",
        requirement_set=requirements,
        kb=kb,
        profile=profile,
        batch_size=8,
    )
    path = tmp_path / "assessments.json"
    write_assessment_set(path, assessment_set)

    assert (
        load_cached(
            path,
            requirements_hash(requirements),
            kb_hash(kb),
        )
        is not None
    )
    assert load_cached(path, "different", kb_hash(kb)) is None
    assert load_cached(path, requirements_hash(requirements), "different") is None


def run_main(
    monkeypatch,
    requirements_path: Path,
    kb_path: Path,
    output: Path,
    *,
    force: bool = False,
) -> None:
    argv = [
        "match_requirements.py",
        "--requirements",
        str(requirements_path),
        "--kb",
        str(kb_path),
        "--candidate",
        "rizaldi-habibie",
        "--job",
        "backend-engineer",
        "--out",
        str(output),
    ]

    if force:
        argv.append("--force")

    monkeypatch.setattr(sys, "argv", argv)
    main()


def test_main_writes_and_reuses_cache(
    tmp_path,
    monkeypatch,
    kb,
    requirements,
):
    requirements_path = tmp_path / "requirements.json"
    requirements_path.write_text(
        json.dumps(requirements.model_dump(mode="json")),
        encoding="utf-8",
    )
    kb_path = tmp_path / "kb.json"
    kb_path.write_text(
        json.dumps(kb.model_dump(mode="json")),
        encoding="utf-8",
    )
    output = tmp_path / "assessments.json"
    calls: list[str] = []

    def fake(prompt, schema, profile, **kwargs):
        calls.append(prompt)
        return AssessmentBatchDraft(
            assessments=[
                make_assessment(requirement.id)
                for requirement in requirements.requirements
            ]
        )

    monkeypatch.setattr(match_requirements, "call_structured", fake)
    monkeypatch.setenv("KB_PROFILE", "ollama-default")

    run_main(monkeypatch, requirements_path, kb_path, output)

    assert output.is_file()
    assert len(calls) == 1

    document = json.loads(output.read_text(encoding="utf-8"))
    assert document["resolved_model"]["model"] == "qwen3:8b"
    assert document["requirements_sha256"] == requirements_hash(requirements)
    assert len(document["assessments"]) == 3

    run_main(monkeypatch, requirements_path, kb_path, output)
    assert len(calls) == 1

    run_main(monkeypatch, requirements_path, kb_path, output, force=True)
    assert len(calls) == 2

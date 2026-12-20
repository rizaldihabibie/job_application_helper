import json
import sys
from pathlib import Path

import pytest

import config
import render_match_report
from schemas.job import Requirement, RequirementSet
from schemas.match import (
    AssessmentSet,
    Confidence,
    MatchReport,
    MatchStatus,
    MatchedNode,
    NodeType,
    RequirementAssessment,
)
from score_match import score_assessments

FIXTURES = Path(__file__).parent / "fixtures" / "jobs"
MODEL_CONFIG = {
    "id": "ollama-omnicoder",
    "provider": "ollama",
    "model": "carstenuhlig/omnicoder-2-9b:latest",
}


def make_requirements(specs) -> RequirementSet:
    return RequirementSet(
        job_title="Backend Engineer",
        company="Acme",
        source_file="job.txt",
        resolved_model=dict(MODEL_CONFIG),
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
    *,
    evidence: str | None = None,
    gaps: list[str] | None = None,
    reasoning: str = "Grounded in the cited evidence.",
) -> RequirementAssessment:
    matched_nodes: list[MatchedNode] = []

    if status in (MatchStatus.MET, MatchStatus.PARTIALLY_MET):
        matched_nodes = [
            MatchedNode(
                node_type=NodeType.RESPONSIBILITY,
                node_id=f"pos-{requirement_id}",
                supporting_text=evidence or f"Evidence for {requirement_id}.",
            )
        ]

    return RequirementAssessment(
        requirement_id=requirement_id,
        status=status,
        confidence=Confidence.HIGH,
        matched_nodes=matched_nodes,
        reasoning=reasoning,
        gaps=gaps or [],
    )


def make_assessment_set(assessments) -> AssessmentSet:
    return AssessmentSet(
        candidate="rizaldi-habibie",
        job="backend-engineer",
        requirements_file="requirements.json",
        kb_file="kb.json",
        requirements_sha256="a" * 64,
        kb_sha256="b" * 64,
        resolved_model=dict(MODEL_CONFIG),
        assessments=assessments,
    )


def build_report(
    specs,
    assessments,
    *,
    generated_at: str = "2026-11-29T00:00:00Z",
) -> MatchReport:
    requirement_set = make_requirements(specs)
    assessment_set = make_assessment_set(assessments)
    score = score_assessments(requirement_set, assessment_set.assessments)
    return render_match_report.build_match_report(
        candidate="rizaldi-habibie",
        job="backend-engineer",
        kb_file="data/career/career_knowledge_base.json",
        jd_file="data/jobs/backend-engineer.txt",
        requirement_set=requirement_set,
        assessment_set=assessment_set,
        score=score,
        generated_at=generated_at,
    )


def test_build_report_validates_and_orders_by_requirements():
    specs = [
        ("req-a", "skill", "must_have"),
        ("req-b", "experience", "nice_to_have"),
        ("req-c", "domain", "unspecified"),
    ]
    assessments = [
        make_assessment("req-c", MatchStatus.UNKNOWN),
        make_assessment("req-a", MatchStatus.MET),
        make_assessment("req-b", MatchStatus.NOT_MET),
    ]

    report = build_report(specs, assessments)

    assert [item.requirement_id for item in report.assessments] == [
        "req-a",
        "req-b",
        "req-c",
    ]
    assert MatchReport.model_validate(report.model_dump(mode="json")) == report
    payload = report.model_dump(mode="json")
    assert "model_config" in payload
    assert payload["model_config"]["requirement_extraction"]["id"] == (
        "ollama-omnicoder"
    )


def test_build_report_rejects_missing_and_extra_assessments():
    specs = [("req-a", "skill", "must_have")]
    requirement_set = make_requirements(specs)
    known = make_assessment("req-a", MatchStatus.MET)
    score = score_assessments(requirement_set, [known])

    def build(assessment_set):
        return render_match_report.build_match_report(
            candidate="rizaldi-habibie",
            job="backend-engineer",
            kb_file="kb.json",
            jd_file="job.txt",
            requirement_set=requirement_set,
            assessment_set=assessment_set,
            score=score,
            generated_at="2026-11-29T00:00:00Z",
        )

    with pytest.raises(ValueError, match="Missing"):
        build(make_assessment_set([]))

    with pytest.raises(ValueError, match="Extra"):
        build(
            make_assessment_set(
                [known, make_assessment("req-extra", MatchStatus.MET)]
            )
        )


def test_strengths_ordered_by_weight_then_id_with_evidence():
    specs = [
        ("req-z", "skill", "nice_to_have"),
        ("req-b", "skill", "must_have"),
        ("req-m", "skill", "unspecified"),
        ("req-a", "skill", "must_have"),
    ]
    assessments = [
        make_assessment("req-z", MatchStatus.MET, evidence="Strong z."),
        make_assessment("req-b", MatchStatus.MET, evidence="Strong b."),
        make_assessment("req-m", MatchStatus.MET, evidence="Strong m."),
        make_assessment("req-a", MatchStatus.MET, evidence="Strong a."),
    ]

    report = build_report(specs, assessments)

    assert report.strengths == [
        "Requirement req-a. \u2014 Strong a.",
        "Requirement req-b. \u2014 Strong b.",
        "Requirement req-m. \u2014 Strong m.",
        "Requirement req-z. \u2014 Strong z.",
    ]


def test_gaps_ordered_by_weight_and_state_what_is_missing():
    specs = [
        ("req-nice", "skill", "nice_to_have"),
        ("req-must", "skill", "must_have"),
        ("req-unspec", "skill", "unspecified"),
    ]
    assessments = [
        make_assessment(
            "req-nice",
            MatchStatus.PARTIALLY_MET,
            gaps=["No production experience."],
        ),
        make_assessment(
            "req-must",
            MatchStatus.NOT_MET,
            gaps=["Missing Kubernetes.", "No cloud deployments."],
        ),
        make_assessment("req-unspec", MatchStatus.NOT_MET),
    ]

    report = build_report(specs, assessments)

    assert report.gaps == [
        "Not met: Requirement req-must. \u2014 Missing Kubernetes.; "
        "No cloud deployments.",
        "Not met: Requirement req-unspec. \u2014 "
        "no supporting evidence in the KB",
        "Partially met: Requirement req-nice. \u2014 "
        "No production experience.",
    ]


def test_unknown_reported_separately_from_strengths_and_gaps():
    specs = [
        ("req-known", "skill", "must_have"),
        ("req-unknown", "domain", "must_have"),
    ]
    assessments = [
        make_assessment("req-known", MatchStatus.MET),
        make_assessment("req-unknown", MatchStatus.UNKNOWN),
    ]

    report = build_report(specs, assessments)
    markdown = render_match_report.render_markdown(report)

    assert all("req-unknown" not in item for item in report.strengths)
    assert all("req-unknown" not in item for item in report.gaps)
    assert "## Unknown" in markdown
    assert "- req-unknown" in markdown


def test_markdown_includes_per_requirement_importance():
    specs = [("req-a", "skill", "must_have")]
    assessments = [make_assessment("req-a", MatchStatus.MET)]

    markdown = render_match_report.render_markdown(
        build_report(specs, assessments)
    )

    assert "- **Importance:** must_have" in markdown
    assert "- **Confidence:** high" in markdown
    assert "- **Matched nodes:**" in markdown


def test_gate_notice_present_when_gated():
    specs = [
        ("req-m1", "skill", "must_have"),
        ("req-m2", "skill", "must_have"),
    ]
    specs += [
        (f"req-n{index}", "skill", "nice_to_have") for index in range(10)
    ]
    assessments = [
        make_assessment("req-m1", MatchStatus.NOT_MET),
        make_assessment("req-m2", MatchStatus.NOT_MET),
    ]
    assessments += [
        make_assessment(f"req-n{index}", MatchStatus.MET) for index in range(10)
    ]

    report = build_report(specs, assessments)
    markdown = render_match_report.render_markdown(report)

    assert report.score.gated is True
    assert "**Must-have gate:** applied" in markdown
    assert "**Gated:** yes" in markdown
    assert "raw 62.5" in markdown


def test_gate_notice_absent_when_not_gated():
    specs = [("req-a", "skill", "must_have")]
    assessments = [make_assessment("req-a", MatchStatus.MET)]

    markdown = render_match_report.render_markdown(
        build_report(specs, assessments)
    )

    assert "**Must-have gate:** not triggered" in markdown
    assert "**Gated:** no" in markdown


def test_markdown_golden_snapshot():
    specs = [
        ("req-auth", "domain", "must_have"),
        ("req-k8s", "skill", "must_have"),
        ("req-docs", "soft", "nice_to_have"),
        ("req-visa", "other", "must_have"),
    ]
    assessments = [
        make_assessment(
            "req-auth",
            MatchStatus.MET,
            evidence="Built a centralized OAuth2 identity provider.",
        ),
        make_assessment(
            "req-k8s",
            MatchStatus.PARTIALLY_MET,
            evidence="Ran containerized workloads.",
            gaps=["Limited Kubernetes operator work."],
            reasoning="Some container experience, no operator ownership.",
        ),
        make_assessment(
            "req-docs",
            MatchStatus.NOT_MET,
            gaps=["No documentation samples."],
            reasoning="No writing evidence in the KB.",
        ),
        make_assessment(
            "req-visa",
            MatchStatus.UNKNOWN,
            reasoning="Work authorization is not in the KB.",
        ),
    ]

    report = build_report(
        specs,
        assessments,
        generated_at="2026-11-29T00:00:00Z",
    )

    expected = (FIXTURES / "match_report_golden.md").read_text(
        encoding="utf-8"
    )
    assert render_match_report.render_markdown(report) == expected


def run_cli(monkeypatch, args):
    monkeypatch.setattr(sys, "argv", ["render_match_report.py", *args])
    render_match_report.main()


def test_cli_writes_deterministic_json_and_markdown(tmp_path, monkeypatch):
    specs = [("req-a", "skill", "must_have")]
    requirements = make_requirements(specs)
    assessment_set = make_assessment_set(
        [make_assessment("req-a", MatchStatus.MET)]
    )
    score = score_assessments(requirements, assessment_set.assessments)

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
    score_path = tmp_path / "score.json"
    score_path.write_text(
        json.dumps(score.model_dump(mode="json")),
        encoding="utf-8",
    )
    out_json = tmp_path / "report.json"
    out_md = tmp_path / "report.md"
    args = [
        "--requirements",
        str(requirements_path),
        "--assessments",
        str(assessments_path),
        "--score",
        str(score_path),
        "--candidate",
        "rizaldi-habibie",
        "--job",
        "backend-engineer",
        "--generated-at",
        "2026-11-29T00:00:00Z",
        "--out-json",
        str(out_json),
        "--out-md",
        str(out_md),
    ]

    run_cli(monkeypatch, args)
    first_json = out_json.read_bytes()
    first_md = out_md.read_bytes()
    assert out_json.is_file() and out_md.is_file()

    run_cli(monkeypatch, args)
    assert out_json.read_bytes() == first_json
    assert out_md.read_bytes() == first_md

    document = json.loads(first_json)
    assert document["score"]["overall"] == 100.0
    assert document["path_used"] == "extract=ai,match=ai"
    assert MatchReport.model_validate(document).candidate == "rizaldi-habibie"

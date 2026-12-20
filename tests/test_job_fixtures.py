import json
import shutil
import sys
from pathlib import Path

import pytest

import ids
import match_requirements
import render_match_report
import run_match
from extract_requirements import validate_requirement_evidence
from kb_index import build_node_index
from normalize_job import derive_job_slug, normalize_job_text
from resolve_matches import resolve_assessments
from schemas.job import RequirementSet
from schemas.match import AssessmentSet, MatchReport, MatchStatus, ScoreBreakdown
from score_match import score_assessments

FIXTURES = Path(__file__).parent / "fixtures" / "jobs"
JD_PATH = FIXTURES / "backend-engineer.txt"
REQUIREMENTS_PATH = FIXTURES / "backend-engineer_requirements.json"
ASSESSMENTS_PATH = FIXTURES / "backend-engineer_assessments.json"
SCORE_PATH = FIXTURES / "backend-engineer_score.json"
REPORT_PATH = FIXTURES / "backend-engineer_match_report.json"
MARKDOWN_PATH = FIXTURES / "backend-engineer_match_report.md"
KB_PATH = FIXTURES / "kb_min.json"
GENERATED_AT = "2026-11-30T00:00:00Z"


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def load_requirements() -> RequirementSet:
    return RequirementSet.model_validate_json(
        REQUIREMENTS_PATH.read_text(encoding="utf-8")
    )


def load_assessments() -> AssessmentSet:
    return AssessmentSet.model_validate_json(
        ASSESSMENTS_PATH.read_text(encoding="utf-8")
    )


def load_score() -> ScoreBreakdown:
    return ScoreBreakdown.model_validate_json(
        SCORE_PATH.read_text(encoding="utf-8")
    )


def load_report() -> MatchReport:
    return MatchReport.model_validate_json(
        REPORT_PATH.read_text(encoding="utf-8")
    )


def test_jd_fixture_normalizes_and_derives_slug():
    normalized = normalize_job_text(JD_PATH.read_text(encoding="utf-8"))

    assert normalized.strip()
    assert derive_job_slug(
        normalized,
        filename=JD_PATH,
        slug="backend-engineer",
    ) == "backend-engineer"
    assert "Build and maintain payment APIs in Go." in normalized


def test_gold_requirements_validate_against_the_jd():
    normalized = normalize_job_text(JD_PATH.read_text(encoding="utf-8"))
    requirements = load_requirements()

    assert validate_requirement_evidence(requirements, normalized) == []
    assert requirements.source_file == JD_PATH.name
    assert [requirement.id for requirement in requirements.requirements] == [
        ids.requirement_id(requirement.text)
        for requirement in requirements.requirements
    ]


def test_gold_assessments_cover_every_status():
    statuses = {
        assessment.status for assessment in load_assessments().assessments
    }

    assert statuses == set(MatchStatus)


def test_gold_assessments_resolve_against_the_kb():
    kb = match_requirements.load_kb(KB_PATH)
    index = build_node_index(kb)
    requirements = load_requirements()
    assessments = load_assessments().assessments

    resolved = resolve_assessments(assessments, requirements, index)

    assert resolved == assessments
    for assessment in resolved:
        for node in assessment.matched_nodes:
            assert node.supporting_text


def test_gold_score_is_reproduced_exactly():
    requirements = load_requirements()
    assessments = load_assessments().assessments

    score = score_assessments(requirements, assessments)

    assert score == load_score()
    assert score.raw_overall == 65.0
    assert score.overall == 49.0
    assert score.band == "weak"
    assert score.gated is True
    assert score.must_have_coverage == 0.3333
    assert score.gate_threshold == 0.5
    assert score.gate_cap == 49.0


def test_gold_report_is_reproduced_exactly():
    requirements = load_requirements()
    assessments = load_assessments()
    score = load_score()

    report = render_match_report.build_match_report(
        candidate="test-candidate",
        job="backend-engineer",
        kb_file="tests/fixtures/jobs/kb_min.json",
        jd_file="tests/fixtures/jobs/backend-engineer.txt",
        requirement_set=requirements,
        assessment_set=assessments,
        score=score,
        generated_at=GENERATED_AT,
    )

    assert report == load_report()
    assert render_match_report.render_markdown(report) == (
        MARKDOWN_PATH.read_text(encoding="utf-8")
    )
    assert report.score.gated is True


def test_gold_report_markdown_has_gate_and_unknown_sections():
    markdown = MARKDOWN_PATH.read_text(encoding="utf-8")

    assert "**Must-have gate:** applied" in markdown
    assert "**Gated:** yes" in markdown
    assert "## Unknown" in markdown
    assert "- req-must-be-authorized-to-work-in-the-eu" in markdown


def test_run_match_reuses_gold_fixtures_offline(monkeypatch, tmp_path):
    prefix = "test-candidate_backend-engineer"
    shutil.copyfile(
        REQUIREMENTS_PATH,
        tmp_path / f"{prefix}_requirements.json",
    )
    shutil.copyfile(
        ASSESSMENTS_PATH,
        tmp_path / f"{prefix}_assessments.json",
    )

    def no_model_call(*_args, **_kwargs):
        raise AssertionError("gold fixtures must not call the model")

    monkeypatch.setattr(run_match, "extract_requirement_set", no_model_call)
    monkeypatch.setattr(run_match, "build_assessment_set", no_model_call)
    monkeypatch.setattr(run_match, "_now", lambda: GENERATED_AT)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "run_match",
            "--kb",
            str(KB_PATH),
            "--jd",
            str(JD_PATH),
            "--slug",
            "backend-engineer",
            "--candidate",
            "test-candidate",
            "--out-dir",
            str(tmp_path),
        ],
    )

    run_match.main()

    report_path = tmp_path / f"{prefix}_match_report.json"
    markdown_path = tmp_path / f"{prefix}_match_report.md"
    assert report_path.is_file()
    assert markdown_path.is_file()

    report = MatchReport.model_validate_json(
        report_path.read_text(encoding="utf-8")
    )
    assert report.score == load_score()
    assert report.assessments == load_report().assessments
    assert report.strengths == load_report().strengths
    assert report.gaps == load_report().gaps
    assert report.generated_at == GENERATED_AT
    assert "**Must-have gate:** applied" in markdown_path.read_text(
        encoding="utf-8"
    )

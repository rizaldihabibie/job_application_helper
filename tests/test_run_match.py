import json
import sys
from pathlib import Path

import pytest

import config
import extract_requirements
import match_requirements
import run_match
from schemas.evidence import Evidence
from schemas.job import Importance, Requirement, RequirementCategory, RequirementSet
from schemas.match import (
    AssessmentSet,
    Confidence,
    MatchReport,
    MatchStatus,
    MatchedNode,
    NodeType,
    RequirementAssessment,
)

FIXTURES = Path(__file__).parent / "fixtures" / "jobs"
KB_PATH = FIXTURES / "kb_min.json"
JOB_TEXT = (
    "Job Title: Backend Engineer\n"
    "Company: Acme\n"
    "\n"
    "Requirements\n"
    "Build payment APIs.\n"
)
MODEL_CONFIG = {
    "id": "test-profile",
    "provider": "ollama",
    "model": "test-model",
}


def fake_requirement_set(jd_text: str, source_file: str) -> RequirementSet:
    return RequirementSet(
        job_title="Backend Engineer",
        company="Acme",
        source_file=source_file,
        jd_sha256=extract_requirements.jd_hash(jd_text),
        resolved_model=dict(MODEL_CONFIG),
        requirements=[
            Requirement(
                id="req-build-payment-apis",
                text="Build payment APIs.",
                category=RequirementCategory.SKILL,
                importance=Importance.MUST_HAVE,
                evidence=[
                    Evidence(
                        source="jd",
                        source_file=source_file,
                        section="Requirements",
                        original_text="Build payment APIs.",
                    )
                ],
            )
        ],
    )


def fake_assessment_set(**kwargs) -> AssessmentSet:
    requirement_set = kwargs["requirement_set"]
    kb = kwargs["kb"]
    return AssessmentSet(
        candidate=kwargs["candidate"],
        job=kwargs["job"],
        requirements_file=kwargs["requirements_file"],
        kb_file=kwargs["kb_file"],
        requirements_sha256=match_requirements.requirements_hash(requirement_set),
        kb_sha256=match_requirements.kb_hash(kb),
        resolved_model=dict(MODEL_CONFIG),
        assessments=[
            RequirementAssessment(
                requirement_id="req-build-payment-apis",
                status=MatchStatus.MET,
                confidence=Confidence.HIGH,
                matched_nodes=[
                    MatchedNode(
                        node_type=NodeType.RESPONSIBILITY,
                        node_id="acme-2020-r01",
                        supporting_text=(
                            "Built payment APIs in Go and cut latency by 30%."
                        ),
                    )
                ],
                reasoning="The KB shows payment APIs built in Go.",
            )
        ],
    )


def install_fakes(monkeypatch):
    calls = {"extract": 0, "match": 0}

    def extract(jd_text, source_file, profile):
        calls["extract"] += 1
        return fake_requirement_set(jd_text, source_file)

    def match(**kwargs):
        calls["match"] += 1
        return fake_assessment_set(**kwargs)

    monkeypatch.setattr(run_match, "extract_requirement_set", extract)
    monkeypatch.setattr(run_match, "build_assessment_set", match)
    return calls


def run_args(tmp_path, *extra):
    return [
        "run_match",
        "--kb",
        str(KB_PATH),
        "--text",
        JOB_TEXT,
        "--slug",
        "backend-engineer",
        "--out-dir",
        str(tmp_path),
        "--model",
        "test-model",
        "--provider",
        "ollama",
        *extra,
    ]


def test_parser_accepts_match_flags(tmp_path):
    args = run_match.build_parser().parse_args(
        [
            "--jd",
            str(tmp_path / "jd.txt"),
            "--slug",
            "backend-engineer",
            "--kb",
            str(tmp_path / "kb.json"),
            "--candidate",
            "test-candidate",
            "--out-dir",
            str(tmp_path / "out"),
            "--model",
            "test-model",
            "--provider",
            "ollama",
            "--force",
        ]
    )

    assert args.jd == tmp_path / "jd.txt"
    assert args.text is None
    assert args.slug == "backend-engineer"
    assert args.candidate == "test-candidate"
    assert args.out_dir == tmp_path / "out"
    assert args.model == "test-model"
    assert args.provider == "ollama"
    assert args.force is True


def test_jd_and_text_are_mutually_exclusive(tmp_path):
    with pytest.raises(SystemExit):
        run_match.build_parser().parse_args(
            ["--jd", "a.txt", "--text", "hello"]
        )


def test_output_paths_use_config_or_out_dir(tmp_path):
    default = run_match.output_paths("test-candidate", "backend-engineer")
    assert default["requirements"] == config.requirements_path(
        "test-candidate", "backend-engineer"
    )
    assert default["assessments"] == config.assessments_path(
        "test-candidate", "backend-engineer"
    )
    assert default["report_json"] == config.match_report_json_path(
        "test-candidate", "backend-engineer"
    )

    flat = run_match.output_paths(
        "test-candidate", "backend-engineer", tmp_path
    )
    assert flat["requirements"] == (
        tmp_path / "test-candidate_backend-engineer_requirements.json"
    )
    assert flat["assessments"] == (
        tmp_path / "test-candidate_backend-engineer_assessments.json"
    )
    assert flat["report_json"] == (
        tmp_path / "test-candidate_backend-engineer_match_report.json"
    )
    assert flat["report_md"] == (
        tmp_path / "test-candidate_backend-engineer_match_report.md"
    )


def test_resolve_candidate_from_kb_name():
    kb = match_requirements.load_kb(KB_PATH)

    assert run_match.resolve_candidate(None, kb) == "test-candidate"
    assert run_match.resolve_candidate("Explicit Name", kb) == "explicit-name"


def test_atomic_write_leaves_no_temp_file(tmp_path):
    target = tmp_path / "nested" / "value.json"

    run_match.atomic_write(target, "content")

    assert target.read_text(encoding="utf-8") == "content"
    assert not run_match.temp_output_path(target).exists()


def test_publish_job_enforces_immutability(tmp_path):
    target = tmp_path / "jd.txt"

    assert run_match.publish_job(target, "one", force=False) is True
    assert run_match.publish_job(target, "one", force=False) is False

    with pytest.raises(SystemExit, match="Refusing to overwrite"):
        run_match.publish_job(target, "two", force=False)

    assert run_match.publish_job(target, "two", force=True) is True
    assert target.read_text(encoding="utf-8") == "two"


def test_read_job_text_requires_a_source():
    args = run_match.build_parser().parse_args([])

    with pytest.raises(SystemExit, match="No job description"):
        run_match.read_job_text(args)


def test_main_runs_all_stages_and_writes_artifacts(
    monkeypatch, tmp_path, capsys
):
    install_fakes(monkeypatch)
    monkeypatch.setattr(sys, "argv", run_args(tmp_path))

    run_match.main()

    prefix = "test-candidate_backend-engineer"
    jd_path = tmp_path / "backend-engineer.txt"
    requirements_path = tmp_path / f"{prefix}_requirements.json"
    assessments_path = tmp_path / f"{prefix}_assessments.json"
    report_json = tmp_path / f"{prefix}_match_report.json"
    report_md = tmp_path / f"{prefix}_match_report.md"

    assert jd_path.read_text(encoding="utf-8") == run_match.normalize_job_text(JOB_TEXT)
    assert requirements_path.is_file()
    assert assessments_path.is_file()
    assert report_json.is_file()
    assert report_md.is_file()

    report = MatchReport.model_validate_json(
        report_json.read_text(encoding="utf-8")
    )
    assert report.candidate == "test-candidate"
    assert report.job == "backend-engineer"
    assert report.score.overall == 100.0
    assert report.assessments[0].requirement_id == "req-build-payment-apis"

    output = capsys.readouterr().out
    assert "J0: normalize job description" in output
    assert "J1: extract requirements" in output
    assert "J2: match requirements" in output
    assert "J3: score assessments" in output
    assert "J4: build and render the report" in output
    assert "Overall: 100.00 / 100 (strong)" in output
    assert "Gated: no" in output
    assert "Requirements: 1" in output


def test_main_reuses_cached_requirements_and_assessments(
    monkeypatch, tmp_path
):
    calls = install_fakes(monkeypatch)
    monkeypatch.setattr(sys, "argv", run_args(tmp_path))

    run_match.main()
    run_match.main()

    assert calls == {"extract": 1, "match": 1}


def test_force_regenerates_even_with_cache(monkeypatch, tmp_path):
    calls = install_fakes(monkeypatch)
    monkeypatch.setattr(sys, "argv", run_args(tmp_path, "--force"))

    run_match.main()
    run_match.main()

    assert calls == {"extract": 2, "match": 2}


def test_main_fails_fast_without_partial_report(monkeypatch, tmp_path):
    install_fakes(monkeypatch)

    def fail_report(**_kwargs):
        raise RuntimeError("render exploded")

    monkeypatch.setattr(run_match, "build_match_report", fail_report)
    monkeypatch.setattr(sys, "argv", run_args(tmp_path))

    with pytest.raises(RuntimeError, match="render exploded"):
        run_match.main()

    prefix = "test-candidate_backend-engineer"
    report_json = tmp_path / f"{prefix}_match_report.json"
    report_md = tmp_path / f"{prefix}_match_report.md"

    assert not report_json.exists()
    assert not report_md.exists()
    assert not list(tmp_path.glob("*.tmp*"))


def test_invalid_requirements_are_not_published(monkeypatch, tmp_path):
    install_fakes(monkeypatch)

    def bad_extract(jd_text, source_file, profile):
        requirement_set = fake_requirement_set(jd_text, source_file)
        requirement_set.requirements[0].evidence[0].original_text = (
            "This text is not in the job description."
        )
        return requirement_set

    monkeypatch.setattr(run_match, "extract_requirement_set", bad_extract)
    monkeypatch.setattr(sys, "argv", run_args(tmp_path))

    with pytest.raises(SystemExit):
        run_match.main()

    prefix = "test-candidate_backend-engineer"
    assert not (tmp_path / f"{prefix}_requirements.json").exists()
    assert not (tmp_path / f"{prefix}_assessments.json").exists()

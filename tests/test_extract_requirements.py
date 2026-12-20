import json
import sys

import pytest

import extract_requirements
from extract_requirements import (
    build_prompt,
    build_requirement_set,
    jd_hash,
    load_cached,
    load_job,
    main,
    validate_requirement_evidence,
    write_requirement_set,
)
from schemas.evidence import Evidence
from schemas.job import RequirementDraft, RequirementSetDraft


def make_draft(
    *,
    text: str = "Experience with Go.",
    original_text: str = "Experience with Go.",
    source_file: str = "senior-backend-engineer.txt",
) -> RequirementSetDraft:
    return RequirementSetDraft(
        job_title="Senior Backend Engineer",
        company="Acme",
        requirements=[
            RequirementDraft(
                text=text,
                category="skill",
                importance="must_have",
                keywords=["Go"],
                evidence=[
                    Evidence(
                        source="jd",
                        source_file=source_file,
                        section="Requirements",
                        original_text=original_text,
                    )
                ],
            )
        ],
    )


def test_build_requirement_set_assigns_ids_and_metadata():
    draft = make_draft()

    result = build_requirement_set(
        draft,
        "Requirements\nExperience with Go.\n",
        "senior-backend-engineer.txt",
        jd_sha256="abc123",
        resolved_model={"id": "ollama-default"},
    )

    assert result.source_file == "senior-backend-engineer.txt"
    assert result.jd_sha256 == "abc123"
    assert result.resolved_model == {"id": "ollama-default"}

    requirement = result.requirements[0]
    assert requirement.id == "req-experience-with-go"
    assert requirement.evidence[0].source == "jd"
    assert requirement.evidence[0].source_file == "senior-backend-engineer.txt"


def test_build_requirement_set_overrides_model_source_metadata():
    draft = make_draft(source_file="wrong.txt")

    result = build_requirement_set(
        draft,
        "Experience with Go.",
        "correct.txt",
    )

    assert result.requirements[0].evidence[0].source_file == "correct.txt"


def test_build_requirement_set_disambiguates_duplicate_text():
    draft = RequirementSetDraft(
        requirements=[
            RequirementDraft(
                text="Experience with Go.",
                category="skill",
                importance="must_have",
            ),
            RequirementDraft(
                text="Experience with Go.",
                category="skill",
                importance="nice_to_have",
            ),
        ]
    )

    result = build_requirement_set(draft, "Experience with Go.", "job.txt")

    assert [item.id for item in result.requirements] == [
        "req-experience-with-go",
        "req-experience-with-go-2",
    ]


def test_validate_evidence_accepts_wrapped_lines():
    jd_text = (
        "Requirements\nExperience implementing centralized\n"
        "authentication and authorization."
    )
    draft = make_draft(
        text=(
            "Experience implementing centralized authentication and "
            "authorization."
        ),
        original_text=(
            "Experience implementing centralized authentication and "
            "authorization."
        ),
    )
    requirement_set = build_requirement_set(draft, jd_text, "job.txt")

    assert validate_requirement_evidence(requirement_set, jd_text) == []


def test_validate_evidence_rejects_altered_text():
    jd_text = "Experience with Go."
    draft = make_draft(original_text="Experience with Python.")
    requirement_set = build_requirement_set(draft, jd_text, "job.txt")

    errors = validate_requirement_evidence(requirement_set, jd_text)

    assert any("not found" in error for error in errors)


def test_validate_evidence_requires_evidence():
    draft = RequirementSetDraft(
        requirements=[
            RequirementDraft(
                text="Experience with Go.",
                category="skill",
                importance="must_have",
            )
        ]
    )
    requirement_set = build_requirement_set(
        draft,
        "Experience with Go.",
        "job.txt",
    )

    errors = validate_requirement_evidence(
        requirement_set,
        "Experience with Go.",
    )

    assert any("no evidence" in error for error in errors)


def test_build_prompt_replaces_placeholders():
    prompt = build_prompt(
        "File: {{SOURCE_FILE}}\n{{JOB_DESCRIPTION}}",
        "JD text",
        "job.txt",
    )

    assert prompt == "File: job.txt\nJD text"


def test_load_job_missing_file_errors(tmp_path):
    with pytest.raises(SystemExit, match="not found"):
        load_job(tmp_path / "missing.txt")


def test_load_job_rejects_empty_file(tmp_path):
    path = tmp_path / "job.txt"
    path.write_text("   \n\n", encoding="utf-8")

    with pytest.raises(SystemExit, match="empty"):
        load_job(path)


def test_load_cached_reuses_matching_hash(tmp_path):
    jd_text = "Experience with Go."
    digest = jd_hash(jd_text)
    requirement_set = build_requirement_set(
        make_draft(),
        jd_text,
        "job.txt",
        jd_sha256=digest,
    )
    path = tmp_path / "requirements.json"
    write_requirement_set(path, requirement_set)

    cached = load_cached(path, digest, "job.txt")

    assert cached is not None
    assert cached.requirements[0].id == "req-experience-with-go"


def test_load_cached_ignores_changed_hash(tmp_path):
    jd_text = "Experience with Go."
    requirement_set = build_requirement_set(
        make_draft(),
        jd_text,
        "job.txt",
        jd_sha256=jd_hash(jd_text),
    )
    path = tmp_path / "requirements.json"
    write_requirement_set(path, requirement_set)

    assert load_cached(path, "different-hash", "job.txt") is None


def test_load_cached_ignores_changed_source_file(tmp_path):
    jd_text = "Experience with Go."
    digest = jd_hash(jd_text)
    requirement_set = build_requirement_set(
        make_draft(),
        jd_text,
        "job.txt",
        jd_sha256=digest,
    )
    path = tmp_path / "requirements.json"
    write_requirement_set(path, requirement_set)

    assert load_cached(path, digest, "other.txt") is None


def run_main(monkeypatch, job_path, output_path, *, force=False):
    argv = [
        "extract_requirements.py",
        "--job",
        str(job_path),
        "--candidate",
        "rizaldi-habibie",
        "--out",
        str(output_path),
    ]

    if force:
        argv.append("--force")

    monkeypatch.setattr(sys, "argv", argv)
    main()


def test_main_writes_requirements_and_reuses_cache(
    tmp_path,
    monkeypatch,
):
    job_path = tmp_path / "senior-backend-engineer.txt"
    job_path.write_text(
        "Requirements\nExperience with Go.\n",
        encoding="utf-8",
    )
    output = tmp_path / "requirements.json"
    calls = []

    def fake_call_structured(prompt, schema, profile, **kwargs):
        calls.append(prompt)
        return make_draft()

    monkeypatch.setattr(
        extract_requirements,
        "call_structured",
        fake_call_structured,
    )
    monkeypatch.setenv("KB_PROFILE", "ollama-default")

    run_main(monkeypatch, job_path, output)

    assert output.is_file()
    assert len(calls) == 1

    document = json.loads(output.read_text(encoding="utf-8"))
    assert document["requirements"][0]["id"] == "req-experience-with-go"
    assert document["jd_sha256"] == jd_hash(
        job_path.read_text(encoding="utf-8")
    )

    run_main(monkeypatch, job_path, output)
    assert len(calls) == 1

    run_main(monkeypatch, job_path, output, force=True)
    assert len(calls) == 2


def test_main_rejects_invalid_evidence(tmp_path, monkeypatch):
    job_path = tmp_path / "job.txt"
    job_path.write_text(
        "Requirements\nExperience with Go.\n",
        encoding="utf-8",
    )
    output = tmp_path / "requirements.json"

    def fake_call_structured(prompt, schema, profile, **kwargs):
        return make_draft(original_text="Experience with Python.")

    monkeypatch.setattr(
        extract_requirements,
        "call_structured",
        fake_call_structured,
    )
    monkeypatch.setenv("KB_PROFILE", "ollama-default")

    with pytest.raises(SystemExit):
        run_main(monkeypatch, job_path, output)

    assert not output.exists()

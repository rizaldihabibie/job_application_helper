import json
import subprocess
import sys
from pathlib import Path

import pytest

from build_knowledge_base import build_knowledge_base, load_semantics
from validate_knowledge_base import (
    load_knowledge_base,
    load_parsed_document,
    validate_knowledge_base,
)

FIXTURES = Path(__file__).parent / "fixtures"
SCRIPT = (
    Path(__file__).parent.parent
    / "scripts"
    / "cv"
    / "knowledge_base"
    / "validate_knowledge_base.py"
)
SOURCE_FILE = "cv_normalized_alex-doe.txt"


@pytest.fixture
def cv_text() -> str:
    return (FIXTURES / "cv_alex_doe.txt").read_text(encoding="utf-8")


@pytest.fixture
def parsed_document():
    return load_parsed_document(FIXTURES / "parsed_alex_doe.json")


@pytest.fixture
def knowledge_base(parsed_document, cv_text):
    semantics, _warnings = load_semantics(
        FIXTURES / "semantics_alex_doe.json"
    )
    return build_knowledge_base(parsed_document, semantics, cv_text)


def validate(knowledge_base, cv_text, parsed_document):
    return validate_knowledge_base(
        knowledge_base,
        cv_text,
        SOURCE_FILE,
        parsed_document,
    )


def test_valid_knowledge_base_passes(
    knowledge_base,
    cv_text,
    parsed_document,
):
    assert validate(knowledge_base, cv_text, parsed_document) == []


def test_validation_without_segmentation_passes(
    knowledge_base,
    cv_text,
):
    assert (
        validate_knowledge_base(
            knowledge_base,
            cv_text,
            SOURCE_FILE,
            None,
        )
        == []
    )


def test_evidence_not_in_cv_fails(
    knowledge_base,
    cv_text,
    parsed_document,
):
    knowledge_base.experiences[0].responsibilities[0].evidence[
        0
    ].original_text = "This sentence is not in the CV."

    errors = validate(knowledge_base, cv_text, parsed_document)

    assert any("was not found in the CV" in error for error in errors)


def test_wrong_source_file_fails(
    knowledge_base,
    cv_text,
    parsed_document,
):
    knowledge_base.experiences[0].evidence[0].source_file = "other.txt"

    errors = validate(knowledge_base, cv_text, parsed_document)

    assert any("source_file" in error for error in errors)


def test_wrong_source_fails(
    knowledge_base,
    cv_text,
    parsed_document,
):
    knowledge_base.experiences[0].evidence[0].source = "ai"

    errors = validate(knowledge_base, cv_text, parsed_document)

    assert any("invalid evidence source" in error for error in errors)


def test_empty_evidence_fails(
    knowledge_base,
    cv_text,
    parsed_document,
):
    knowledge_base.experiences[0].responsibilities[0].evidence = []

    errors = validate(knowledge_base, cv_text, parsed_document)

    assert any("content has no evidence" in error for error in errors)


def test_duplicate_id_fails(
    knowledge_base,
    cv_text,
    parsed_document,
):
    knowledge_base.skills[1].id = knowledge_base.skills[0].id

    errors = validate(knowledge_base, cv_text, parsed_document)

    assert any("duplicate id" in error for error in errors)


def test_invalid_id_format_fails(
    knowledge_base,
    cv_text,
    parsed_document,
):
    knowledge_base.experiences[0].responsibilities[0].id = "bad-id"

    errors = validate(knowledge_base, cv_text, parsed_document)

    assert any("invalid id format" in error for error in errors)


def test_duplicate_responsibility_fails(
    knowledge_base,
    cv_text,
    parsed_document,
):
    duplicate = knowledge_base.experiences[0].responsibilities[0].model_copy(
        deep=True
    )
    duplicate.id = "acme-corp-2020-r03"
    knowledge_base.experiences[0].responsibilities.append(duplicate)

    errors = validate(knowledge_base, cv_text, parsed_document)

    assert any("duplicate responsibility" in error for error in errors)


def test_empty_start_date_fails(
    knowledge_base,
    cv_text,
    parsed_document,
):
    knowledge_base.experiences[0].start_date = ""

    errors = validate(knowledge_base, cv_text, parsed_document)

    assert any("empty start_date" in error for error in errors)


def test_placeholder_name_fails(
    knowledge_base,
    cv_text,
    parsed_document,
):
    knowledge_base.profile.name = "John Doe"

    errors = validate(knowledge_base, cv_text, parsed_document)

    assert any("placeholder" in error for error in errors)
    assert any("does not match the CV name line" in error for error in errors)


def test_name_mismatch_fails(
    knowledge_base,
    cv_text,
    parsed_document,
):
    knowledge_base.profile.name = "Alex"

    errors = validate(knowledge_base, cv_text, parsed_document)

    assert any("does not match the CV name line" in error for error in errors)


def test_orphan_technology_fails(
    knowledge_base,
    cv_text,
    parsed_document,
):
    knowledge_base.experiences[0].technologies.append("Rust")

    errors = validate(knowledge_base, cv_text, parsed_document)

    assert any("not backed by a responsibility" in error for error in errors)


def test_missing_skill_rollup_fails(
    knowledge_base,
    cv_text,
    parsed_document,
):
    knowledge_base.skills = [
        skill for skill in knowledge_base.skills
        if skill.name != "API Development"
    ]

    errors = validate(knowledge_base, cv_text, parsed_document)

    assert any("missing from the KB roll-up" in error for error in errors)


def test_unbacked_achievement_fails(
    knowledge_base,
    cv_text,
    parsed_document,
):
    knowledge_base.achievements[0].description = "Invented achievement"

    errors = validate(knowledge_base, cv_text, parsed_document)

    assert any("not backed by responsibility" in error for error in errors)


def test_overlapping_segmentation_fails(
    knowledge_base,
    cv_text,
    parsed_document,
):
    parsed_document.experiences[0].end_line = 11

    errors = validate(knowledge_base, cv_text, parsed_document)

    assert any("segmentation:" in error for error in errors)


def test_evidence_outside_experience_fails(
    knowledge_base,
    cv_text,
    parsed_document,
):
    parsed_document.experiences[1].responsibilities[0].evidence[
        0
    ].original_text = "- Built APIs with Python and FastAPI."

    errors = validate(knowledge_base, cv_text, parsed_document)

    assert any("outside experience" in error for error in errors)


def test_kb_and_parsed_mismatch_fails(
    knowledge_base,
    cv_text,
    parsed_document,
):
    parsed_document.experiences = parsed_document.experiences[:1]

    errors = validate(knowledge_base, cv_text, parsed_document)

    assert any(
        "KB experiences do not match parsed experiences" in error
        for error in errors
    )


def test_invalid_knowledge_base_json_fails(tmp_path):
    path = tmp_path / "kb.json"
    path.write_text("{}", encoding="utf-8")

    with pytest.raises(ValueError, match="Invalid knowledge base"):
        load_knowledge_base(path)


def test_cli_exit_codes(
    knowledge_base,
    cv_text,
    tmp_path,
):
    cv_path = tmp_path / SOURCE_FILE
    cv_path.write_text(cv_text, encoding="utf-8")

    kb_path = tmp_path / "kb.json"
    kb_path.write_text(
        knowledge_base.model_dump_json(indent=2),
        encoding="utf-8",
    )

    def run_validator() -> subprocess.CompletedProcess:
        return subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                "--kb",
                str(kb_path),
                "--cv",
                str(cv_path),
                "--parsed",
                str(FIXTURES / "parsed_alex_doe.json"),
            ],
            capture_output=True,
            text=True,
            cwd=Path(__file__).parent.parent,
        )

    valid = run_validator()
    assert valid.returncode == 0, valid.stdout + valid.stderr
    assert "Validation PASSED" in valid.stdout

    data = json.loads(kb_path.read_text(encoding="utf-8"))
    data["profile"]["name"] = "John Doe"
    kb_path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    invalid = run_validator()
    assert invalid.returncode == 1
    assert "Validation FAILED" in invalid.stdout

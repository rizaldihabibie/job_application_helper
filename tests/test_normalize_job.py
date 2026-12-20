import argparse
import sys

import pytest

from normalize_job import (
    derive_job_slug,
    main,
    normalize_job_text,
    read_input,
    write_job,
)


def test_normalize_job_text_applies_doc01_cleanup():
    raw = "\ufeff  Senior   Backend Engineer \t\n\n\n  Build   APIs.  \u200b\n"

    assert normalize_job_text(raw) == "Senior Backend Engineer\nBuild APIs."


def test_derive_slug_from_explicit():
    assert (
        derive_job_slug("ignored", slug="Senior Backend Engineer")
        == "senior-backend-engineer"
    )


def test_derive_slug_from_job_title_line():
    text = "About us\nJob Title: Senior Backend Engineer\nBuild APIs."

    assert derive_job_slug(text) == "senior-backend-engineer"


def test_derive_slug_from_position_line_with_dash():
    assert (
        derive_job_slug("Position - Staff Platform Engineer")
        == "staff-platform-engineer"
    )


def test_derive_slug_from_company_when_no_title():
    assert derive_job_slug("Company: Acme Corp") == "acme-corp"


def test_derive_slug_from_filename_when_no_labels():
    assert (
        derive_job_slug(
            "We are hiring.",
            filename="Senior Backend Engineer.txt",
        )
        == "senior-backend-engineer"
    )


def test_derive_slug_from_first_line():
    assert (
        derive_job_slug("Senior Backend Engineer\nBuild APIs.")
        == "senior-backend-engineer"
    )


def test_explicit_slug_wins_over_labels_and_filename():
    text = "Job Title: Staff Engineer\nCompany: Acme"

    assert (
        derive_job_slug(text, filename="other.txt", slug="my-job")
        == "my-job"
    )


def test_invalid_explicit_slug_fails():
    with pytest.raises(ValueError, match="slug must contain"):
        derive_job_slug("Job Title: Backend Engineer", slug="...")


def test_unsluggable_input_fails():
    with pytest.raises(ValueError, match="Could not derive"):
        derive_job_slug("...")


def test_write_job_creates_file(tmp_path):
    path = tmp_path / "jobs" / "senior-backend-engineer.txt"

    assert write_job(path, "Hello\n") is True
    assert path.read_text(encoding="utf-8") == "Hello\n"


def test_write_job_is_noop_for_same_content(tmp_path):
    path = tmp_path / "job.txt"
    write_job(path, "Hello\n")

    assert write_job(path, "Hello\n") is False


def test_write_job_refuses_different_content_without_force(tmp_path):
    path = tmp_path / "job.txt"
    write_job(path, "Hello\n")

    with pytest.raises(SystemExit, match="Refusing to overwrite"):
        write_job(path, "Different\n")

    assert path.read_text(encoding="utf-8") == "Hello\n"


def test_write_job_force_overwrites(tmp_path):
    path = tmp_path / "job.txt"
    write_job(path, "Hello\n")

    assert write_job(path, "Different\n", force=True) is True
    assert path.read_text(encoding="utf-8") == "Different\n"


def test_read_input_missing_file_errors(tmp_path):
    args = argparse.Namespace(text=None, file=tmp_path / "missing.txt")

    with pytest.raises(SystemExit, match="not found"):
        read_input(args)


def test_cli_writes_normalized_job(tmp_path, monkeypatch, capsys):
    output = tmp_path / "job.txt"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "normalize_job.py",
            "--text",
            "Job Title: Senior Backend Engineer\n\n\nBuild APIs.",
            "--out",
            str(output),
        ],
    )

    main()

    assert output.read_text(encoding="utf-8") == (
        "Job Title: Senior Backend Engineer\nBuild APIs."
    )
    assert "senior-backend-engineer" in capsys.readouterr().out


def test_cli_rejects_empty_job(tmp_path, monkeypatch):
    output = tmp_path / "job.txt"
    monkeypatch.setattr(
        sys,
        "argv",
        ["normalize_job.py", "--text", "   \n\n  ", "--out", str(output)],
    )

    with pytest.raises(SystemExit, match="empty"):
        main()

    assert not output.exists()

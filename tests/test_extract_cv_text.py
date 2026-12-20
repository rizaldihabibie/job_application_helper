import subprocess
from pathlib import Path

import pytest

import extract_cv_text
from extract_cv_text import (
    extract_text_from_pdf,
    extract_with_pypdf,
    has_pdftotext,
    normalize_pdf_text,
)
from normalize_cv_text import normalize_text

FIXTURES = Path(__file__).parent / "fixtures"
CV_PDF_FIXTURE = FIXTURES / "cv_rizaldi_habibie.pdf"


def test_has_pdftotext_uses_shutil_which(monkeypatch):
    monkeypatch.setattr(
        extract_cv_text.shutil,
        "which",
        lambda name: "/usr/bin/pdftotext",
    )
    assert has_pdftotext()

    monkeypatch.setattr(
        extract_cv_text.shutil,
        "which",
        lambda name: None,
    )
    assert not has_pdftotext()


def test_prefers_pdftotext_when_available(monkeypatch):
    monkeypatch.setattr(extract_cv_text, "has_pdftotext", lambda: True)
    monkeypatch.setattr(
        extract_cv_text,
        "extract_with_pdftotext",
        lambda path: "primary\n",
    )
    monkeypatch.setattr(
        extract_cv_text,
        "extract_with_pypdf",
        lambda path: "fallback\n",
    )

    assert extract_text_from_pdf(Path("cv.pdf")) == "primary\n"


def test_falls_back_to_pypdf_when_pdftotext_is_missing(monkeypatch):
    monkeypatch.setattr(extract_cv_text, "has_pdftotext", lambda: False)
    monkeypatch.setattr(
        extract_cv_text,
        "extract_with_pypdf",
        lambda path: "fallback\n",
    )

    assert extract_text_from_pdf(Path("cv.pdf")) == "fallback\n"


def test_falls_back_to_pypdf_when_pdftotext_fails(monkeypatch):
    def fail(path):
        raise subprocess.CalledProcessError(1, ["pdftotext"])

    monkeypatch.setattr(extract_cv_text, "has_pdftotext", lambda: True)
    monkeypatch.setattr(extract_cv_text, "extract_with_pdftotext", fail)
    monkeypatch.setattr(
        extract_cv_text,
        "extract_with_pypdf",
        lambda path: "fallback\n",
    )

    assert extract_text_from_pdf(Path("cv.pdf")) == "fallback\n"


def test_pypdf_extracts_the_real_cv_with_layout():
    text = extract_with_pypdf(CV_PDF_FIXTURE)

    assert "Rizaldi Habibie" in text
    assert "POS Malaysia" in text
    assert "Professional Summary" in text
    assert "Nov 2024" in text


def test_pypdf_output_survives_stage_b_normalization():
    raw = normalize_pdf_text(extract_with_pypdf(CV_PDF_FIXTURE))
    normalized = normalize_text(raw)

    assert "POS Malaysia" in normalized
    assert "Professional Summary" in normalized
    assert "Nov 2024" in normalized


def test_normalize_pdf_text_normalizes_newlines_and_trailing_space():
    assert normalize_pdf_text("a  \r\nb\r\n\r\n") == "a\nb\n"

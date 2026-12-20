import importlib

import config
import normalize_cv_text
from materialize_experiences import resolve_cv_path
from schemas.segmentation import Segmentation

segment = importlib.import_module("segment_experiences")


def test_finalize_creates_named_normalized_file(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "RAW_DIR", tmp_path)

    source = tmp_path / "cv_normalized.txt"
    source.write_text("Rizaldi Habibie\nProfessional Summary\n", encoding="utf-8")

    destination = normalize_cv_text.finalize_normalized_cv("Rizaldi Habibie", source)

    assert destination == tmp_path / "cv_normalized_rizaldi-habibie.txt"
    assert destination.read_text(encoding="utf-8") == source.read_text(
        encoding="utf-8"
    )


def test_finalize_is_a_noop_when_already_named(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "RAW_DIR", tmp_path)

    destination = tmp_path / "cv_normalized_rizaldi-habibie.txt"
    destination.write_text("Rizaldi Habibie\n", encoding="utf-8")

    result = normalize_cv_text.finalize_normalized_cv("Rizaldi Habibie", destination)

    assert result == destination


def test_resolve_cv_path_prefers_segmentation_source_file(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "RAW_DIR", tmp_path)

    expected = tmp_path / "cv_normalized_rizaldi-habibie.txt"
    expected.write_text("Rizaldi Habibie\n", encoding="utf-8")

    segmentation = Segmentation(
        candidate_name="Rizaldi Habibie",
        source_file="cv_normalized_rizaldi-habibie.txt",
    )

    assert resolve_cv_path(segmentation, None) == expected


def test_resolve_cv_path_explicit_path_wins(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "RAW_DIR", tmp_path)

    explicit = tmp_path / "custom.txt"
    explicit.write_text("x", encoding="utf-8")

    segmentation = Segmentation(
        candidate_name="Rizaldi Habibie",
        source_file="cv_normalized_rizaldi-habibie.txt",
    )

    assert resolve_cv_path(segmentation, explicit) == explicit


def test_resolve_cv_path_falls_back_to_default(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "RAW_DIR", tmp_path)

    segmentation = Segmentation(
        candidate_name="Rizaldi Habibie",
        source_file="does-not-exist.txt",
    )

    assert resolve_cv_path(segmentation, None) == config.CV_NORMALIZED_PATH


def test_default_cv_path_prefers_single_finalized_file(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "RAW_DIR", tmp_path)

    finalized = tmp_path / "cv_normalized_rizaldi-habibie.txt"
    finalized.write_text("Rizaldi Habibie\n", encoding="utf-8")

    assert segment.default_cv_path() == finalized


def test_default_cv_path_uses_temp_when_ambiguous(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "RAW_DIR", tmp_path)

    (tmp_path / "cv_normalized_a.txt").write_text("a", encoding="utf-8")
    (tmp_path / "cv_normalized_b.txt").write_text("b", encoding="utf-8")

    assert segment.default_cv_path() == config.CV_NORMALIZED_PATH

import json
import os
import sys
from pathlib import Path

import pytest

import run_pipeline


def test_parser_accepts_pipeline_flags(tmp_path):
    args = run_pipeline.build_parser().parse_args(
        [
            "--pdf",
            str(tmp_path / "cv.pdf"),
            "--model",
            "model-name",
            "--provider",
            "ollama",
            "--force-resegment",
            "--fallback-only",
            "--output",
            str(tmp_path / "kb.json"),
        ]
    )

    assert args.pdf == tmp_path / "cv.pdf"
    assert args.model == "model-name"
    assert args.provider == "ollama"
    assert args.force_resegment is True
    assert args.fallback_only is True
    assert args.output == tmp_path / "kb.json"


def test_stage_environment_sets_model_and_provider():
    env = run_pipeline.stage_environment("model-name", "ollama")

    assert env["KB_MODEL"] == "model-name"
    assert env["KB_PROVIDER"] == "ollama"


def test_stage_environment_leaves_overrides_unset():
    env = run_pipeline.stage_environment(None, None)

    assert "KB_MODEL" not in env
    assert "KB_PROVIDER" not in env


def test_stage_convert_and_normalize(monkeypatch, tmp_path):
    pdf_path = tmp_path / "cv.pdf"
    pdf_path.write_bytes(b"pdf")
    text_path = tmp_path / "cv_pdftotext.txt"
    normalized_path = tmp_path / "cv_normalized.txt"

    monkeypatch.setattr(run_pipeline.config, "CV_TEXT_PATH", text_path)
    monkeypatch.setattr(
        run_pipeline.config,
        "CV_NORMALIZED_PATH",
        normalized_path,
    )
    monkeypatch.setattr(
        run_pipeline,
        "extract_text_from_pdf",
        lambda _path: "  Hello  \n\nWorld  \n",
    )

    run_pipeline.stage_convert(pdf_path)
    run_pipeline.stage_normalize()

    assert text_path.read_text(encoding="utf-8") == "  Hello  \n\nWorld  \n"
    assert normalized_path.read_text(encoding="utf-8") == "Hello\nWorld"


def test_write_if_changed_preserves_mtime(tmp_path):
    path = tmp_path / "value.txt"

    assert run_pipeline.write_if_changed(path, "one") is True

    os.utime(path, (100, 100))

    assert run_pipeline.write_if_changed(path, "one") is False
    assert path.stat().st_mtime == 100

    assert run_pipeline.write_if_changed(path, "two") is True
    assert path.read_text(encoding="utf-8") == "two"


def test_stage_convert_requires_a_pdf(tmp_path):
    with pytest.raises(SystemExit, match="CV PDF not found"):
        run_pipeline.stage_convert(tmp_path / "missing.pdf")


def test_should_segment_uses_mtimes(monkeypatch, tmp_path):
    segments = tmp_path / "segments.json"
    cv_path = tmp_path / "cv_normalized.txt"

    monkeypatch.setattr(run_pipeline.config, "SEGMENTS_PATH", segments)
    monkeypatch.setattr(run_pipeline.config, "CV_NORMALIZED_PATH", cv_path)

    assert run_pipeline.should_segment(False) is True

    cv_path.write_text("cv", encoding="utf-8")
    segments.write_text("{}", encoding="utf-8")
    os.utime(segments, (100, 100))
    os.utime(cv_path, (200, 200))

    assert run_pipeline.should_segment(False) is True
    assert run_pipeline.should_segment(True) is True

    os.utime(segments, (300, 300))

    assert run_pipeline.should_segment(False) is False


def test_run_stage_fails_fast(monkeypatch):
    class Result:
        returncode = 1

    monkeypatch.setattr(
        run_pipeline.subprocess,
        "run",
        lambda *_args, **_kwargs: Result(),
    )

    with pytest.raises(SystemExit, match="failed"):
        run_pipeline.run_stage("Stage X", ["echo", "hi"])


def test_main_cleans_staged_output_on_failure(monkeypatch, tmp_path):
    output = tmp_path / "kb.json"
    staged = run_pipeline.temp_output_path(output)

    monkeypatch.setattr(sys, "argv", ["run_pipeline", "--output", str(output)])
    monkeypatch.setattr(run_pipeline, "stage_convert", lambda _pdf: None)
    monkeypatch.setattr(run_pipeline, "stage_normalize", lambda: None)
    monkeypatch.setattr(run_pipeline, "should_segment", lambda _force: False)

    def fail_stage(_name, _command, _env=None):
        staged.write_text("partial", encoding="utf-8")
        raise SystemExit("failed")

    monkeypatch.setattr(run_pipeline, "run_stage", fail_stage)

    with pytest.raises(SystemExit):
        run_pipeline.main()

    assert not staged.exists()


def test_main_publishes_valid_output(monkeypatch, tmp_path):
    output = tmp_path / "kb.json"
    segments = tmp_path / "segments.json"
    segments.write_text(
        json.dumps({"path_used": "ai"}),
        encoding="utf-8",
    )

    knowledge_base = {
        "profile": {"name": "Alex Doe"},
        "experiences": [{"responsibilities": [{}, {}]}],
        "skills": [],
        "achievements": [],
        "themes": [],
    }

    monkeypatch.setattr(sys, "argv", ["run_pipeline", "--output", str(output)])
    monkeypatch.setattr(run_pipeline.config, "SEGMENTS_PATH", segments)
    monkeypatch.setattr(run_pipeline, "stage_convert", lambda _pdf: None)
    monkeypatch.setattr(run_pipeline, "stage_normalize", lambda: None)
    monkeypatch.setattr(run_pipeline, "should_segment", lambda _force: False)

    def fake_stage(name, command, _env=None):
        if not name.startswith("Stage F"):
            return

        staged = Path(command[command.index("--out") + 1])
        staged.write_text(json.dumps(knowledge_base), encoding="utf-8")

    monkeypatch.setattr(run_pipeline, "run_stage", fake_stage)

    run_pipeline.main()

    assert output.exists()
    assert not run_pipeline.temp_output_path(output).exists()
    assert json.loads(output.read_text(encoding="utf-8")) == knowledge_base


def test_main_does_not_publish_when_validation_fails(monkeypatch, tmp_path):
    output = tmp_path / "kb.json"
    segments = tmp_path / "segments.json"
    segments.write_text(
        json.dumps({"path_used": "ai"}),
        encoding="utf-8",
    )

    monkeypatch.setattr(sys, "argv", ["run_pipeline", "--output", str(output)])
    monkeypatch.setattr(run_pipeline.config, "SEGMENTS_PATH", segments)
    monkeypatch.setattr(run_pipeline, "stage_convert", lambda _pdf: None)
    monkeypatch.setattr(run_pipeline, "stage_normalize", lambda: None)
    monkeypatch.setattr(run_pipeline, "should_segment", lambda _force: False)

    def failing_stage(name, command, _env=None):
        if name.startswith("Stage F"):
            staged = Path(command[command.index("--out") + 1])
            staged.write_text("{}", encoding="utf-8")
            return

        if name.startswith("Stage G"):
            raise SystemExit("validation failed")

    monkeypatch.setattr(run_pipeline, "run_stage", failing_stage)

    with pytest.raises(SystemExit):
        run_pipeline.main()

    assert not output.exists()
    assert not run_pipeline.temp_output_path(output).exists()

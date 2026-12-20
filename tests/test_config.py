import pytest

import config
from schemas.job import RequirementCategory


def test_default_profile_is_free_opencode():
    profile = config.resolve_profile()

    assert profile.provider == "opencode"
    assert profile.model == "opencode/deepseek-v4.1-flash-free"


def test_default_stage_uses_stage_model_map():
    profile = config.resolve_stage("semantic_extraction")

    assert profile.id == "opencode-default"
    assert profile.provider == "opencode"


def test_judge_defaults_to_a_different_profile():
    judge = config.resolve_stage("judge")
    under_test = config.resolve_stage("cv_rewriting")

    assert judge.id != under_test.id


def test_env_model_override_wins_over_default(monkeypatch):
    monkeypatch.setenv("KB_MODEL", "local/override")

    assert config.resolve_profile().model == "local/override"


def test_env_provider_override(monkeypatch):
    monkeypatch.setenv("KB_PROVIDER", "ollama")

    assert config.resolve_profile().provider == "ollama"


def test_explicit_overrides_win_over_env(monkeypatch):
    monkeypatch.setenv("KB_MODEL", "from-env")

    profile = config.resolve_profile(overrides={"model": "from-explicit"})

    assert profile.model == "from-explicit"


def test_env_temperature_is_cast(monkeypatch):
    monkeypatch.setenv("KB_TEMPERATURE", "0.4")

    assert config.resolve_profile().temperature == 0.4


def test_invalid_env_value_fails_loudly(monkeypatch):
    monkeypatch.setenv("KB_TEMPERATURE", "hot")

    with pytest.raises(ValueError, match="KB_TEMPERATURE"):
        config.resolve_profile()


def test_unknown_profile_fails():
    with pytest.raises(ValueError, match="Unknown model profile"):
        config.resolve_profile("does-not-exist")


def test_unknown_stage_fails():
    with pytest.raises(ValueError, match="Unknown stage"):
        config.resolve_stage("does-not-exist")


def test_unknown_override_field_fails():
    with pytest.raises(ValueError, match="Unknown model profile fields"):
        config.resolve_profile(overrides={"modle": "typo"})


def test_kb_profile_env_selects_profile(monkeypatch):
    monkeypatch.setenv("KB_PROFILE", "ollama-omnicoder")

    profile = config.resolve_stage("segmentation")

    assert profile.provider == "ollama"
    assert profile.model == "carstenuhlig/omnicoder-2-9b:latest"


def test_normalized_cv_path_uses_candidate_slug():
    path = config.normalized_cv_path("Rizaldi Habibie")

    assert path.name == "cv_normalized_rizaldi-habibie.txt"
    assert path.parent == config.RAW_DIR


def test_normalized_cv_path_without_name_is_legacy_path():
    assert config.normalized_cv_path() == config.CV_NORMALIZED_PATH


def test_normalized_cv_path_rejects_blank_name():
    with pytest.raises(ValueError, match="candidate_name"):
        config.normalized_cv_path("...")


def test_require_ollama_rejects_non_ollama():
    with pytest.raises(RuntimeError, match="only supports the 'ollama' provider"):
        config.require_ollama(config.resolve_profile())


def test_require_ollama_returns_profile():
    profile = config.resolve_profile("ollama-default")

    assert config.require_ollama(profile) is profile


def test_resolved_config_records_every_stage_and_profile():
    resolved = config.resolved_config()

    assert set(resolved["stage_model_map"]) == set(config.AI_STAGES)
    assert set(resolved["profiles"]) == set(config.AI_STAGES)
    assert resolved["profiles"]["segmentation"]["model"]


def test_resolved_config_for_single_stage():
    resolved = config.resolved_config("judge")

    assert resolved["id"] == "ollama-default"
    assert resolved["provider"] == "ollama"


def test_job_path_uses_slug():
    path = config.job_path("Senior Backend Engineer")

    assert path.name == "senior-backend-engineer.txt"
    assert path.parent == config.JOBS_DIR


def test_job_path_rejects_blank_slug():
    with pytest.raises(ValueError, match="job_slug"):
        config.job_path("...")


def test_match_artifact_paths():
    candidate = "Rizaldi Habibie"
    job = "Senior Backend Engineer"

    requirements = config.requirements_path(candidate, job)
    assessments = config.assessments_path(candidate, job)
    report_json = config.match_report_json_path(candidate, job)
    report_md = config.match_report_md_path(candidate, job)

    assert requirements.name == (
        "rizaldi-habibie_senior-backend-engineer_requirements.json"
    )
    assert assessments.name == (
        "rizaldi-habibie_senior-backend-engineer_assessments.json"
    )
    assert requirements.parent == config.PROCESSED_DIR
    assert assessments.parent == config.PROCESSED_DIR
    assert report_json.name == (
        "rizaldi-habibie_senior-backend-engineer_match_report.json"
    )
    assert report_md.name == (
        "rizaldi-habibie_senior-backend-engineer_match_report.md"
    )
    assert report_json.parent == config.REPORTS_DIR
    assert report_md.parent == config.REPORTS_DIR


@pytest.mark.parametrize(
    ("candidate", "job", "match"),
    [
        ("...", "job", "candidate"),
        ("candidate", "...", "job"),
    ],
)
def test_match_artifact_paths_reject_blank_parts(candidate, job, match):
    with pytest.raises(ValueError, match=match):
        config.requirements_path(candidate, job)


def test_job_matching_stages_are_configured():
    assert "requirement_extraction" in config.AI_STAGES
    assert "requirement_matching" in config.AI_STAGES
    assert set(config.DEFAULT_STAGE_MODEL_MAP) == set(config.AI_STAGES)


def test_scoring_defaults():
    scoring = config.resolve_scoring_config()

    assert dict(scoring.coverage_factors) == {
        "met": 1.0,
        "partially_met": 0.5,
        "not_met": 0.0,
    }
    assert dict(scoring.importance_weights) == {
        "must_have": 3.0,
        "unspecified": 2.0,
        "nice_to_have": 1.0,
    }
    assert scoring.must_have_threshold == 0.5
    assert scoring.must_have_cap == 49.0
    assert dict(scoring.band_cutoffs) == {"strong": 75.0, "moderate": 50.0}
    assert scoring.categories == tuple(
        item.value for item in RequirementCategory
    )


def test_scoring_env_overrides(monkeypatch):
    monkeypatch.setenv("JM_MUST_HAVE_THRESHOLD", "0.7")
    monkeypatch.setenv("JM_MUST_HAVE_CAP", "40")
    monkeypatch.setenv("JM_STRONG_BAND", "80")
    monkeypatch.setenv("JM_MODERATE_BAND", "60")

    scoring = config.resolve_scoring_config()

    assert scoring.must_have_threshold == 0.7
    assert scoring.must_have_cap == 40.0
    assert dict(scoring.band_cutoffs) == {"strong": 80.0, "moderate": 60.0}


def test_scoring_overrides_win_over_env(monkeypatch):
    monkeypatch.setenv("JM_MUST_HAVE_THRESHOLD", "0.7")

    scoring = config.resolve_scoring_config(
        overrides={"must_have_threshold": 0.9}
    )

    assert scoring.must_have_threshold == 0.9


def test_invalid_threshold_fails_loudly(monkeypatch):
    monkeypatch.setenv("JM_MUST_HAVE_THRESHOLD", "1.5")

    with pytest.raises(ValueError, match="must_have_threshold"):
        config.resolve_scoring_config()


def test_invalid_cap_fails_loudly(monkeypatch):
    monkeypatch.setenv("JM_MUST_HAVE_CAP", "101")

    with pytest.raises(ValueError, match="must_have_cap"):
        config.resolve_scoring_config()


def test_invalid_band_order_fails_loudly(monkeypatch):
    monkeypatch.setenv("JM_STRONG_BAND", "70")
    monkeypatch.setenv("JM_MODERATE_BAND", "80")

    with pytest.raises(ValueError, match="band cutoffs"):
        config.resolve_scoring_config()


def test_unknown_scoring_override_fails():
    with pytest.raises(ValueError, match="Unknown scoring config fields"):
        config.resolve_scoring_config(overrides={"threshold": 0.5})


def test_per_stage_profile_env_overrides_global(monkeypatch):
    monkeypatch.setenv("KB_PROFILE", "ollama-default")
    monkeypatch.setenv("KB_PROFILE_REQUIREMENT_MATCHING", "ollama-omnicoder")

    profile = config.resolve_stage("requirement_matching")

    assert profile.id == "ollama-omnicoder"


def test_per_stage_profile_env_is_stage_specific(monkeypatch):
    monkeypatch.setenv("KB_PROFILE_REQUIREMENT_MATCHING", "ollama-omnicoder")

    extraction = config.resolve_stage("requirement_extraction")
    matching = config.resolve_stage("requirement_matching")

    assert extraction.id == "opencode-default"
    assert matching.id == "ollama-omnicoder"


def test_resolved_match_config_records_scoring_and_models():
    resolved = config.resolved_match_config()

    assert resolved["scoring"]["must_have_threshold"] == 0.5
    assert resolved["scoring"]["must_have_cap"] == 49.0
    assert set(resolved["models"]) == {
        "requirement_extraction",
        "requirement_matching",
    }
    assert resolved["models"]["requirement_matching"]["model"]

"""Single configuration seam for pipeline paths and model selection.

Precedence: built-in defaults < environment variables < explicit overrides.
"""

from __future__ import annotations

import os
from dataclasses import asdict, dataclass, field, fields, replace
from pathlib import Path
from typing import Any, Mapping

from ids import slugify
from schemas.job import RequirementCategory

PROJECT_ROOT = Path(__file__).resolve().parents[1]

DATA_DIR = PROJECT_ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
CAREER_DIR = DATA_DIR / "career"
PROMPTS_DIR = PROJECT_ROOT / "prompts"

CV_PDF_PATH = RAW_DIR / "cv.pdf"
CV_TEXT_PATH = RAW_DIR / "cv_pdftotext.txt"
CV_NORMALIZED_PATH = RAW_DIR / "cv_normalized.txt"
SEGMENTS_PATH = PROCESSED_DIR / "experience_segments.json"
PARSED_EXPERIENCES_PATH = PROCESSED_DIR / "parsed_experiences.json"
SEMANTICS_PATH = PROCESSED_DIR / "semantic_extractions.json"
SEMANTICS_NORMALIZED_PATH = PROCESSED_DIR / "semantic_extractions_normalized.json"
KB_PATH = CAREER_DIR / "career_knowledge_base.json"

JOBS_DIR = DATA_DIR / "jobs"
REPORTS_DIR = DATA_DIR / "reports"

COVERAGE_FACTORS: dict[str, float] = {
    "met": 1.0,
    "partially_met": 0.5,
    "not_met": 0.0,
}

IMPORTANCE_WEIGHTS: dict[str, float] = {
    "must_have": 3.0,
    "unspecified": 2.0,
    "nice_to_have": 1.0,
}

MUST_HAVE_THRESHOLD = 0.5
MUST_HAVE_CAP = 49.0

BAND_CUTOFFS: dict[str, float] = {
    "strong": 75.0,
    "moderate": 50.0,
}

MATCH_BATCH_SIZE = 8

REQUIREMENT_CATEGORIES: tuple[str, ...] = tuple(
    category.value for category in RequirementCategory
)


@dataclass(frozen=True)
class ScoringConfig:
    coverage_factors: Mapping[str, float]
    importance_weights: Mapping[str, float]
    must_have_threshold: float
    must_have_cap: float
    band_cutoffs: Mapping[str, float]
    categories: tuple[str, ...]

    def as_dict(self) -> dict[str, Any]:
        return {
            "coverage_factors": dict(self.coverage_factors),
            "importance_weights": dict(self.importance_weights),
            "must_have_threshold": self.must_have_threshold,
            "must_have_cap": self.must_have_cap,
            "band_cutoffs": dict(self.band_cutoffs),
            "categories": list(self.categories),
        }


AI_STAGES = (
    "segmentation",
    "semantic_extraction",
    "requirement_extraction",
    "requirement_matching",
    "cv_rewriting",
    "faithfulness_check",
    "judge",
)


def normalized_cv_path(candidate_name: str | None = None) -> Path:
    if candidate_name is None:
        return CV_NORMALIZED_PATH

    slug = slugify(candidate_name)
    if not slug:
        raise ValueError(
            "candidate_name must contain at least one alphanumeric character"
        )

    return RAW_DIR / f"cv_normalized_{slug}.txt"


def _slug_part(value: str, label: str) -> str:
    slug = slugify(value)
    if not slug:
        raise ValueError(
            f"{label} must contain at least one alphanumeric character"
        )
    return slug


def job_path(job_slug: str) -> Path:
    return JOBS_DIR / f"{_slug_part(job_slug, 'job_slug')}.txt"


def _match_artifact_path(
    directory: Path,
    candidate: str,
    job: str,
    suffix: str,
) -> Path:
    candidate_slug = _slug_part(candidate, "candidate")
    job_slug = _slug_part(job, "job")
    return directory / f"{candidate_slug}_{job_slug}_{suffix}"


def requirements_path(candidate: str, job: str) -> Path:
    return _match_artifact_path(
        PROCESSED_DIR, candidate, job, "requirements.json"
    )


def assessments_path(candidate: str, job: str) -> Path:
    return _match_artifact_path(
        PROCESSED_DIR, candidate, job, "assessments.json"
    )


def match_report_json_path(candidate: str, job: str) -> Path:
    return _match_artifact_path(
        REPORTS_DIR, candidate, job, "match_report.json"
    )


def match_report_md_path(candidate: str, job: str) -> Path:
    return _match_artifact_path(
        REPORTS_DIR, candidate, job, "match_report.md"
    )


@dataclass(frozen=True)
class ModelProfile:
    id: str
    provider: str
    model: str
    base_url: str | None = None
    api_key_env: str | None = None
    temperature: float = 0.0
    max_tokens: int = 4096
    timeout_s: int = 120
    retries: int = 2
    structured_output: str = "json_schema"
    options: Mapping[str, Any] = field(default_factory=dict)

    def with_overrides(
        self, overrides: Mapping[str, Any] | None = None
    ) -> "ModelProfile":
        if not overrides:
            return self

        allowed = {item.name for item in fields(ModelProfile)}
        unknown = set(overrides) - allowed
        if unknown:
            raise ValueError(f"Unknown model profile fields: {sorted(unknown)}")

        return replace(self, **overrides)

    def as_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["options"] = dict(self.options)
        return data


PROFILES: dict[str, ModelProfile] = {
    "opencode-default": ModelProfile(
        id="opencode-default",
        provider="opencode",
        model="opencode/deepseek-v4.1-flash-free",
        api_key_env="OPENCODE_API_KEY",
        structured_output="json_schema",
    ),
    "ollama-default": ModelProfile(
        id="ollama-default",
        provider="ollama",
        model="qwen3:8b",
        structured_output="json_schema",
    ),
    "ollama-omnicoder": ModelProfile(
        id="ollama-omnicoder",
        provider="ollama",
        model="carstenuhlig/omnicoder-2-9b:latest",
        structured_output="json_schema",
    ),
}

DEFAULT_STAGE_MODEL_MAP: dict[str, str] = {
    stage: "opencode-default" for stage in AI_STAGES
}
DEFAULT_STAGE_MODEL_MAP["judge"] = "ollama-default"

_MODEL_ENV_FIELDS: dict[str, tuple[str, type]] = {
    "KB_PROVIDER": ("provider", str),
    "KB_MODEL": ("model", str),
    "KB_BASE_URL": ("base_url", str),
    "KB_TEMPERATURE": ("temperature", float),
    "KB_MAX_TOKENS": ("max_tokens", int),
    "KB_TIMEOUT_S": ("timeout_s", int),
    "KB_RETRIES": ("retries", int),
    "KB_STRUCTURED_OUTPUT": ("structured_output", str),
}


def _env_value(name: str, caster: type) -> Any | None:
    raw = os.environ.get(name)
    if raw is None or raw == "":
        return None

    try:
        return caster(raw)
    except ValueError as error:
        raise ValueError(f"Invalid value for {name}: {raw!r}") from error


def _stage_profile_env(stage: str) -> str:
    return f"KB_PROFILE_{stage.upper()}"


def resolve_profile(
    profile: str | ModelProfile | None = None,
    overrides: Mapping[str, Any] | None = None,
) -> ModelProfile:
    if isinstance(profile, ModelProfile):
        base = profile
    else:
        profile_id = profile or os.environ.get("KB_PROFILE") or "opencode-default"
        try:
            base = PROFILES[profile_id]
        except KeyError:
            raise ValueError(
                f"Unknown model profile {profile_id!r}. "
                f"Known profiles: {sorted(PROFILES)}"
            ) from None

    env_overrides: dict[str, Any] = {}
    for env_name, (field_name, caster) in _MODEL_ENV_FIELDS.items():
        value = _env_value(env_name, caster)
        if value is not None:
            env_overrides[field_name] = value

    return base.with_overrides(env_overrides).with_overrides(overrides)


def resolve_stage(
    stage: str,
    profile: str | ModelProfile | None = None,
    overrides: Mapping[str, Any] | None = None,
) -> ModelProfile:
    if stage not in DEFAULT_STAGE_MODEL_MAP:
        raise ValueError(
            f"Unknown stage {stage!r}. Known stages: {sorted(DEFAULT_STAGE_MODEL_MAP)}"
        )

    selected = (
        profile
        or os.environ.get(_stage_profile_env(stage))
        or os.environ.get("KB_PROFILE")
        or DEFAULT_STAGE_MODEL_MAP[stage]
    )
    return resolve_profile(selected, overrides)


def resolved_config(stage: str | None = None) -> dict[str, Any]:
    if stage is not None:
        return resolve_stage(stage).as_dict()

    return {
        "stage_model_map": dict(DEFAULT_STAGE_MODEL_MAP),
        "profiles": {name: resolve_stage(name).as_dict() for name in AI_STAGES},
    }


_SCORING_ENV_FIELDS: dict[str, tuple[str, type]] = {
    "JM_MUST_HAVE_THRESHOLD": ("must_have_threshold", float),
    "JM_MUST_HAVE_CAP": ("must_have_cap", float),
    "JM_STRONG_BAND": ("strong", float),
    "JM_MODERATE_BAND": ("moderate", float),
}


def _validate_scoring_config(config: ScoringConfig) -> None:
    for status, factor in config.coverage_factors.items():
        if not 0.0 <= factor <= 1.0:
            raise ValueError(
                f"Invalid coverage factor for {status!r}: {factor}"
            )

    for importance, weight in config.importance_weights.items():
        if weight <= 0.0:
            raise ValueError(
                f"Invalid importance weight for {importance!r}: {weight}"
            )

    if not 0.0 <= config.must_have_threshold <= 1.0:
        raise ValueError(
            "must_have_threshold must be between 0 and 1, got "
            f"{config.must_have_threshold}"
        )

    if not 0.0 <= config.must_have_cap <= 100.0:
        raise ValueError(
            "must_have_cap must be between 0 and 100, got "
            f"{config.must_have_cap}"
        )

    moderate = config.band_cutoffs["moderate"]
    strong = config.band_cutoffs["strong"]

    if not 0.0 <= moderate < strong <= 100.0:
        raise ValueError(
            "band cutoffs must satisfy 0 <= moderate < strong <= 100, got "
            f"moderate={moderate}, strong={strong}"
        )


def resolve_scoring_config(
    overrides: Mapping[str, Any] | None = None,
) -> ScoringConfig:
    must_have_threshold = MUST_HAVE_THRESHOLD
    must_have_cap = MUST_HAVE_CAP
    band_cutoffs = dict(BAND_CUTOFFS)

    for env_name, (field_name, caster) in _SCORING_ENV_FIELDS.items():
        value = _env_value(env_name, caster)
        if value is None:
            continue

        if field_name in band_cutoffs:
            band_cutoffs[field_name] = value
        elif field_name == "must_have_threshold":
            must_have_threshold = value
        elif field_name == "must_have_cap":
            must_have_cap = value

    if overrides:
        allowed = {
            "must_have_threshold",
            "must_have_cap",
            "strong",
            "moderate",
        }
        unknown = set(overrides) - allowed
        if unknown:
            raise ValueError(
                f"Unknown scoring config fields: {sorted(unknown)}"
            )

        for key, value in overrides.items():
            if key in band_cutoffs:
                band_cutoffs[key] = float(value)
            elif key == "must_have_threshold":
                must_have_threshold = float(value)
            elif key == "must_have_cap":
                must_have_cap = float(value)

    scoring = ScoringConfig(
        coverage_factors=dict(COVERAGE_FACTORS),
        importance_weights=dict(IMPORTANCE_WEIGHTS),
        must_have_threshold=must_have_threshold,
        must_have_cap=must_have_cap,
        band_cutoffs=band_cutoffs,
        categories=REQUIREMENT_CATEGORIES,
    )
    _validate_scoring_config(scoring)

    return scoring


def resolve_batch_size(overrides: int | None = None) -> int:
    value = overrides
    if value is None:
        value = _env_value("JM_BATCH_SIZE", int)
    if value is None:
        value = MATCH_BATCH_SIZE

    if value < 1:
        raise ValueError(f"Batch size must be at least 1, got {value}")

    return value


def resolved_match_config() -> dict[str, Any]:
    return {
        "scoring": resolve_scoring_config().as_dict(),
        "models": {
            stage: resolve_stage(stage).as_dict()
            for stage in ("requirement_extraction", "requirement_matching")
        },
    }


def require_ollama(profile: ModelProfile) -> ModelProfile:
    if profile.provider != "ollama":
        raise RuntimeError(
            f"Profile {profile.id!r} uses provider {profile.provider!r}, but this "
            "script only supports the 'ollama' provider. Set "
            "KB_PROFILE=ollama-default (or KB_PROVIDER=ollama with KB_MODEL=<model>)."
        )

    return profile

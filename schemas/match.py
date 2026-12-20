from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

__all__ = [
    "AssessmentBatchDraft",
    "AssessmentSet",
    "Confidence",
    "MatchReport",
    "MatchStatus",
    "MatchedNode",
    "NodeType",
    "RequirementAssessment",
    "ScoreBreakdown",
]


class MatchStatus(StrEnum):
    MET = "met"
    PARTIALLY_MET = "partially_met"
    NOT_MET = "not_met"
    UNKNOWN = "unknown"


class Confidence(StrEnum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class NodeType(StrEnum):
    EXPERIENCE = "experience"
    RESPONSIBILITY = "responsibility"
    SKILL = "skill"
    TECHNOLOGY = "technology"
    ACHIEVEMENT = "achievement"
    EDUCATION = "education"
    CERTIFICATION = "certification"
    THEME = "theme"


class MatchedNode(BaseModel):
    node_type: NodeType
    node_id: str = Field(min_length=1)
    supporting_text: str = Field(
        default="",
        description="KB evidence original_text; resolved and filled by Python.",
    )


class RequirementAssessment(BaseModel):
    requirement_id: str = Field(min_length=1)
    status: MatchStatus
    confidence: Confidence
    matched_nodes: list[MatchedNode] = Field(default_factory=list)
    reasoning: str = Field(min_length=1)
    gaps: list[str] = Field(default_factory=list)


class AssessmentBatchDraft(BaseModel):
    assessments: list[RequirementAssessment] = Field(default_factory=list)


class AssessmentSet(BaseModel):
    candidate: str = Field(min_length=1)
    job: str = Field(min_length=1)
    requirements_file: str = Field(min_length=1)
    kb_file: str = Field(min_length=1)
    requirements_sha256: str = Field(min_length=1)
    kb_sha256: str = Field(min_length=1)
    resolved_model: dict
    assessments: list[RequirementAssessment] = Field(default_factory=list)


class ScoreBreakdown(BaseModel):
    overall: float | None = None
    raw_overall: float | None = None
    band: str | None = None
    gated: bool = False
    gate_threshold: float
    gate_cap: float
    by_category: dict[str, float] = Field(default_factory=dict)
    by_importance: dict[str, float] = Field(default_factory=dict)
    must_have_coverage: float | None = None
    contributions: list[dict] = Field(default_factory=list)


class MatchReport(BaseModel):
    model_config = ConfigDict(
        populate_by_name=True,
        serialize_by_alias=True,
    )

    candidate: str = Field(min_length=1)
    job: str = Field(min_length=1)
    kb_file: str = Field(min_length=1)
    jd_file: str = Field(min_length=1)
    resolved_model_config: dict = Field(
        alias="model_config",
        description="Resolved J1/J2 model configuration.",
    )
    score: ScoreBreakdown
    assessments: list[RequirementAssessment] = Field(default_factory=list)
    strengths: list[str] = Field(default_factory=list)
    gaps: list[str] = Field(default_factory=list)
    generated_at: str = Field(min_length=1)
    path_used: str = Field(min_length=1)

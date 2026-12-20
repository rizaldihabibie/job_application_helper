from enum import StrEnum

from pydantic import BaseModel, Field

from schemas.evidence import Evidence

__all__ = [
    "Importance",
    "Requirement",
    "RequirementCategory",
    "RequirementDraft",
    "RequirementSet",
    "RequirementSetDraft",
]


class RequirementCategory(StrEnum):
    SKILL = "skill"
    EXPERIENCE = "experience"
    DOMAIN = "domain"
    EDUCATION = "education"
    CERTIFICATION = "certification"
    SOFT = "soft"
    OTHER = "other"


class Importance(StrEnum):
    MUST_HAVE = "must_have"
    NICE_TO_HAVE = "nice_to_have"
    UNSPECIFIED = "unspecified"


class RequirementDraft(BaseModel):
    text: str = Field(min_length=1)
    category: RequirementCategory
    importance: Importance
    keywords: list[str] = Field(default_factory=list)
    evidence: list[Evidence] = Field(default_factory=list)


class Requirement(RequirementDraft):
    id: str = Field(
        min_length=1,
        pattern=r"^req-[a-z0-9]+(?:-[a-z0-9]+)*$",
    )


class RequirementSetDraft(BaseModel):
    job_title: str | None = None
    company: str | None = None
    requirements: list[RequirementDraft] = Field(default_factory=list)


class RequirementSet(BaseModel):
    job_title: str | None = None
    company: str | None = None
    source_file: str = Field(min_length=1)
    requirements: list[Requirement] = Field(default_factory=list)
    jd_sha256: str | None = None
    resolved_model: dict | None = None

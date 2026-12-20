from typing import Any

from pydantic import BaseModel, Field, field_validator

from schemas.evidence import Evidence

__all__ = [
    "SemanticExtraction",
    "SemanticExtractionRecord",
    "SemanticResponsibility",
    "coerce_achievement_list",
]


def coerce_achievement_list(value: object) -> list[str]:
    """Return achievements as a clean, deduplicated ``list[str]``."""
    if value is None:
        return []

    if isinstance(value, str):
        value = [value]

    if not isinstance(value, list):
        return []

    achievements = []
    seen = set()

    for item in value:
        if not isinstance(item, str):
            continue

        description = item.strip()

        if not description:
            continue

        key = description.casefold()

        if key in seen:
            continue

        seen.add(key)
        achievements.append(description)

    return achievements


class SemanticExtraction(BaseModel):
    skills: list[str] = Field(default_factory=list)
    technologies: list[str] = Field(default_factory=list)
    achievement: list[str] = Field(default_factory=list)
    themes: list[str] = Field(default_factory=list)

    @field_validator("achievement", mode="before")
    @classmethod
    def _coerce_achievement(cls, value: object) -> list[str]:
        return coerce_achievement_list(value)


class SemanticResponsibility(BaseModel):
    description: str
    evidence: list[Evidence] = Field(default_factory=list)


class SemanticExtractionRecord(BaseModel):
    key: str
    experience_id: str
    company: str
    title: str
    responsibility: SemanticResponsibility
    semantics: SemanticExtraction
    resolved_model: dict[str, Any] | None = None

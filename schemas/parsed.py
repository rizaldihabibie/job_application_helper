from pydantic import BaseModel, Field

from schemas.evidence import Evidence
from schemas.segmentation import SectionSpan

__all__ = [
    "ParsedCertification",
    "ParsedDocument",
    "ParsedEducation",
    "ParsedExperience",
    "ParsedProject",
    "ParsedResponsibility",
    "TechnologyGroup",
]


class ParsedResponsibility(BaseModel):
    id: str
    description: str
    evidence: list[Evidence] = Field(default_factory=list)


class ParsedExperience(BaseModel):
    id: str
    title: str
    company: str
    start_date: str
    end_date: str | None = None
    location: str | None = None
    section_label: str | None = None
    company_description: str | None = None
    start_line: int
    end_line: int
    raw_text: str
    responsibilities: list[ParsedResponsibility] = Field(default_factory=list)
    technologies: list[str] = Field(default_factory=list)
    field_sources: dict[str, str] = Field(default_factory=dict)


class ParsedEducation(BaseModel):
    degree: str
    institution: str
    country: str | None = None
    start_year: int | None = None
    end_year: int | None = None
    evidence: list[Evidence] = Field(default_factory=list)


class ParsedCertification(BaseModel):
    name: str
    issuer: str
    year: int | None = None
    evidence: list[Evidence] = Field(default_factory=list)


class ParsedProject(BaseModel):
    id: str
    name: str
    description: str
    technologies: list[str] = Field(default_factory=list)
    evidence: list[Evidence] = Field(default_factory=list)


class TechnologyGroup(BaseModel):
    label: str
    items: list[str] = Field(default_factory=list)
    evidence: list[Evidence] = Field(default_factory=list)


class ParsedDocument(BaseModel):
    source_file: str
    candidate_name: str
    path_used: str = "ai"
    fallback_reason: str | None = None
    warnings: list[str] = Field(default_factory=list)
    sections: list[SectionSpan] = Field(default_factory=list)
    experiences: list[ParsedExperience] = Field(default_factory=list)
    education: list[ParsedEducation] = Field(default_factory=list)
    certifications: list[ParsedCertification] = Field(default_factory=list)
    projects: list[ParsedProject] = Field(default_factory=list)
    technology_groups: list[TechnologyGroup] = Field(default_factory=list)
    technologies: list[str] = Field(default_factory=list)

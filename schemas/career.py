from pydantic import BaseModel, Field

from schemas.evidence import Evidence

__all__ = [
    "Achievement",
    "CareerKnowledgeBase",
    "CareerTheme",
    "Certification",
    "Education",
    "Evidence",
    "Experience",
    "Profile",
    "Project",
    "Responsibility",
    "Skill",
]


class Profile(BaseModel):

    name: str
    headline: str
    professional_summary: str
    years_of_experience: int | None = None
    primary_focus: list[str] = Field(default_factory=list)
    preferred_roles: list[str] = Field(default_factory=list)


class Responsibility(BaseModel):

    id: str
    description: str
    skills: list[str] = Field(default_factory=list)
    technologies: list[str] = Field(default_factory=list)
    themes: list[str] = Field(default_factory=list)
    achievements: list[str] = Field(default_factory=list)
    evidence: list[Evidence] = Field(default_factory=list)


class Experience(BaseModel):

    id: str
    company: str
    title: str
    start_date: str
    end_date: str | None = None
    location: str | None = None
    responsibilities: list[Responsibility] = Field(default_factory=list)
    technologies: list[str] = Field(default_factory=list)
    evidence: list[Evidence] = Field(default_factory=list)


class Achievement(BaseModel):

    id: str
    experience_id: str
    description: str
    source_responsibility_id: str | None = None
    skills: list[str] = Field(default_factory=list)
    evidence: list[Evidence] = Field(default_factory=list)


class Skill(BaseModel):

    id: str
    name: str
    category: str | None = None
    evidence: list[Evidence] = Field(default_factory=list)


class Project(BaseModel):

    id: str
    name: str
    description: str
    project_type: str | None = None
    technologies: list[str] = Field(default_factory=list)
    evidence: list[Evidence] = Field(default_factory=list)


class Education(BaseModel):

    degree: str
    institution: str
    country: str | None = None
    start_year: int | None = None
    end_year: int | None = None
    evidence: list[Evidence] = Field(default_factory=list)


class Certification(BaseModel):

    name: str
    issuer: str
    year: int | None = None
    evidence: list[Evidence] = Field(default_factory=list)


class CareerTheme(BaseModel):

    id: str
    name: str
    description: str
    evidence: list[Evidence] = Field(default_factory=list)


class CareerKnowledgeBase(BaseModel):

    profile: Profile
    experiences: list[Experience] = Field(default_factory=list)
    skills: list[Skill] = Field(default_factory=list)
    achievements: list[Achievement] = Field(default_factory=list)
    projects: list[Project] = Field(default_factory=list)
    education: list[Education] = Field(default_factory=list)
    certifications: list[Certification] = Field(default_factory=list)
    themes: list[CareerTheme] = Field(default_factory=list)
    source_file: str | None = None
    warnings: list[str] = Field(default_factory=list)

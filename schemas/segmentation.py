from typing import Literal

from pydantic import BaseModel, Field, field_validator

SectionKind = Literal[
    "header",
    "summary",
    "experience",
    "education",
    "certifications",
    "projects",
    "technologies",
    "other",
]

_KIND_ALIASES = {
    "contact": "header",
    "profile": "summary",
    "work": "experience",
    "employment": "experience",
    "jobs": "experience",
    "job": "experience",
    "skill": "technologies",
    "skills": "technologies",
    "technical": "technologies",
    "tools": "technologies",
    "education": "education",
    "certification": "certifications",
    "courses": "certifications",
    "project": "projects",
    "portfolio": "projects",
}


class SectionSpan(BaseModel):
    label: str
    kind: SectionKind = "other"
    start_line: int
    end_line: int

    @field_validator("kind", mode="before")
    @classmethod
    def _normalize_kind(cls, value: object) -> str:
        if not isinstance(value, str):
            return "other"

        normalized = value.strip().casefold()

        if normalized in SectionKind.__args__:
            return normalized

        return _KIND_ALIASES.get(normalized, "other")


class ExperienceSpan(BaseModel):
    start_line: int
    end_line: int
    header_line: int | None = None
    title: str | None = None
    company: str | None = None
    start_date: str | None = None
    end_date: str | None = None
    location: str | None = None
    section_label: str | None = None


class Segmentation(BaseModel):
    candidate_name: str
    sections: list[SectionSpan] = Field(default_factory=list)
    experiences: list[ExperienceSpan] = Field(default_factory=list)
    source_file: str | None = None
    path_used: str = "ai"
    fallback_reason: str | None = None
    warnings: list[str] = Field(default_factory=list)


def repair_sections(
    segmentation: Segmentation,
    lines: list[str],
) -> list[str]:
    warnings: list[str] = []
    sections = sorted(segmentation.sections, key=lambda item: item.start_line)

    for index, section in enumerate(sections):
        next_start = (
            sections[index + 1].start_line
            if index + 1 < len(sections)
            else len(lines) + 1
        )

        if section.end_line >= next_start:
            old_end = section.end_line
            section.end_line = next_start - 1
            warnings.append(
                f"trimmed {section.label!r} end_line "
                f"{old_end} -> {section.end_line}"
            )

        heading_only = (
            section.start_line == section.end_line
            and 1 <= section.start_line <= len(lines)
            and lines[section.start_line - 1].strip().casefold()
            == section.label.strip().casefold()
        )

        if heading_only and section.end_line < next_start - 1:
            old_end = section.end_line
            section.end_line = next_start - 1
            warnings.append(
                f"extended heading-only {section.label!r} end_line "
                f"{old_end} -> {section.end_line}"
            )

    if sections:
        last_content_line = len(lines)

        while last_content_line > 0 and not lines[last_content_line - 1].strip():
            last_content_line -= 1

        last_section = sections[-1]

        if last_section.end_line < last_content_line:
            old_end = last_section.end_line
            last_section.end_line = last_content_line
            warnings.append(
                f"extended trailing {last_section.label!r} end_line "
                f"{old_end} -> {last_content_line}"
            )

    segmentation.sections = sections

    return warnings


def repair_experiences(segmentation: Segmentation) -> list[str]:
    warnings: list[str] = []
    experiences = sorted(
        segmentation.experiences,
        key=lambda item: (item.start_line, item.end_line),
    )

    for index, experience in enumerate(experiences):
        if index + 1 >= len(experiences):
            break

        next_start = experiences[index + 1].start_line

        if next_start <= experience.start_line:
            continue

        if experience.end_line >= next_start:
            old_end = experience.end_line
            experience.end_line = next_start - 1
            warnings.append(
                f"trimmed experience {experience.start_line}..{old_end} "
                f"end_line -> {experience.end_line}"
            )

    segmentation.experiences = experiences

    return warnings


def validate_segmentation(
    segmentation: Segmentation,
    line_count: int,
) -> list[str]:
    errors: list[str] = []

    if not segmentation.candidate_name.strip():
        errors.append("candidate_name is empty")

    if not segmentation.experiences:
        errors.append("no experiences were located")

    previous_end = 0
    for index, section in enumerate(segmentation.sections):
        if section.start_line < 1 or section.end_line > line_count:
            errors.append(
                f"sections[{index}] is out of bounds: "
                f"{section.start_line}..{section.end_line}"
            )
        if section.start_line > section.end_line:
            errors.append(f"sections[{index}] is inverted")
        if section.start_line <= previous_end:
            errors.append(
                f"sections[{index}] line span is not ordered or overlaps"
            )
        previous_end = max(previous_end, section.end_line)

    previous_end = 0
    for index, experience in enumerate(segmentation.experiences):
        if experience.start_line < 1 or experience.end_line > line_count:
            errors.append(
                f"experiences[{index}] is out of bounds: "
                f"{experience.start_line}..{experience.end_line}"
            )
        if experience.start_line > experience.end_line:
            errors.append(f"experiences[{index}] is inverted")
        if experience.start_line <= previous_end:
            errors.append(
                f"experiences[{index}] line span is not ordered or overlaps"
            )
        previous_end = max(previous_end, experience.end_line)

        if experience.header_line is not None and not (
            experience.start_line <= experience.header_line <= experience.end_line
        ):
            errors.append(
                f"experiences[{index}] header_line is outside its span"
            )

    experience_sections = [
        section for section in segmentation.sections if section.kind == "experience"
    ]

    if experience_sections:
        for index, experience in enumerate(segmentation.experiences):
            contained = any(
                section.start_line <= experience.start_line
                and experience.end_line <= section.end_line
                for section in experience_sections
            )
            if not contained:
                errors.append(
                    f"experiences[{index}] is outside the experience section"
                )

    return errors

import argparse
import json
import re
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
SCRIPTS_DIR = Path(__file__).resolve().parents[2]
EXTRACTION_DIR = SCRIPTS_DIR / "cv" / "extraction"
for path in (PROJECT_ROOT, SCRIPTS_DIR, EXTRACTION_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import config
import ids
from normalize_semantics import TECHNOLOGY_NORMALIZATION, normalize_name
from materialize_experiences import load_cv_text, resolve_cv_path
from schemas.career import (
    Achievement,
    CareerKnowledgeBase,
    CareerTheme,
    Certification,
    Education,
    Experience,
    Profile,
    Project,
    Responsibility,
    Skill,
)
from schemas.evidence import Evidence
from schemas.parsed import ParsedDocument
from schemas.semantic import SemanticExtraction, SemanticExtractionRecord

__all__ = [
    "build_knowledge_base",
    "build_profile",
    "load_parsed_document",
    "load_semantics",
    "write_knowledge_base",
]


def collapse_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def canonical_technology(name: str) -> str:
    return normalize_name(name, TECHNOLOGY_NORMALIZATION)


def clean_strings(values, canonicalize=None) -> list[str]:
    cleaned_values = []
    seen = set()

    for value in values or []:
        if not isinstance(value, str):
            continue

        text = value.strip()

        if not text:
            continue

        if canonicalize is not None:
            text = canonicalize(text)

        key = text.casefold()

        if key in seen:
            continue

        seen.add(key)
        cleaned_values.append(text)

    return cleaned_values


def evidence_identity(evidence: Evidence) -> tuple[str, str, str, str]:
    return (
        evidence.source,
        evidence.source_file,
        evidence.section or "",
        evidence.original_text,
    )


def merge_evidence(target: list[Evidence], items: list[Evidence]) -> None:
    seen = {evidence_identity(item) for item in target}

    for item in items:
        identity = evidence_identity(item)

        if identity in seen:
            continue

        seen.add(identity)
        target.append(item)


def index_key(experience_id: str, description: str) -> str:
    return f"{experience_id}:{description}"


def load_parsed_document(path: Path) -> ParsedDocument:
    if not path.exists():
        raise FileNotFoundError(
            f"Parsed experiences not found: {path}. "
            "Run stage C2 (materialize_experiences.py) first."
        )

    try:
        return ParsedDocument.model_validate_json(
            path.read_text(encoding="utf-8")
        )
    except Exception as error:
        raise ValueError(
            f"Invalid parsed experiences file {path}: {error}"
        ) from error


def load_semantics(
    path: Path,
) -> tuple[dict[str, SemanticExtractionRecord], list[str]]:
    if not path.exists():
        raise FileNotFoundError(
            f"Normalized semantics not found: {path}. "
            "Run stages D and E first."
        )

    data = json.loads(path.read_text(encoding="utf-8"))

    if not isinstance(data, list):
        raise ValueError("Expected semantic records to be a JSON array.")

    records = {}
    warnings = []

    for index, item in enumerate(data, start=1):
        try:
            record = SemanticExtractionRecord.model_validate(item)
        except Exception as error:
            raise ValueError(
                f"Invalid semantic record #{index}: {error}"
            ) from error

        key = record.key or index_key(
            record.experience_id,
            record.responsibility.description,
        )

        if key in records:
            warnings.append(f"Duplicate semantic record ignored: {key}")
            continue

        records[key] = record

    return records, warnings


def summary_from_document(
    document: ParsedDocument,
    cv_text: str,
) -> str:
    lines = cv_text.splitlines()

    for section in document.sections:
        if section.kind != "summary":
            continue

        content = [
            line.strip()
            for line in lines[section.start_line : section.end_line]
            if line.strip()
        ]

        return collapse_whitespace(" ".join(content))

    return ""


def headline_from_summary(summary: str) -> str:
    if not summary:
        return ""

    match = re.match(r"(.+?[.!?])(?:\s|$)", summary)

    return match.group(1).strip() if match else summary


def years_from_summary(summary: str) -> int | None:
    match = re.search(r"(\d+)\+?\s+years?", summary, re.IGNORECASE)

    return int(match.group(1)) if match else None


def build_profile(
    document: ParsedDocument,
    cv_text: str,
) -> Profile:
    summary = summary_from_document(document, cv_text)

    return Profile(
        name=document.candidate_name,
        headline=headline_from_summary(summary),
        professional_summary=summary,
        years_of_experience=years_from_summary(summary),
    )


def add_skill(
    index: dict[str, Skill],
    taken_ids: set[str],
    name: str,
    evidence: list[Evidence],
) -> None:
    key = name.casefold()

    if key not in index:
        identifier = ids.unique_id(ids.skill_id(name), taken_ids)
        taken_ids.add(identifier)
        index[key] = Skill(id=identifier, name=name, evidence=[])

    merge_evidence(index[key].evidence, evidence)


def add_theme(
    index: dict[str, CareerTheme],
    taken_ids: set[str],
    name: str,
    evidence: list[Evidence],
) -> None:
    key = name.casefold()

    if key not in index:
        identifier = ids.unique_id(ids.theme_id(name), taken_ids)
        taken_ids.add(identifier)
        index[key] = CareerTheme(
            id=identifier,
            name=name,
            description=name,
            evidence=[],
        )

    merge_evidence(index[key].evidence, evidence)


def build_experience_evidence(
    parsed_experience,
    source_file: str,
) -> list[Evidence]:
    header_text = (
        parsed_experience.raw_text.splitlines()[0].strip()
        if parsed_experience.raw_text
        else ""
    )

    if not header_text:
        return []

    return [
        Evidence(
            source="cv",
            source_file=source_file,
            section=parsed_experience.section_label,
            original_text=header_text,
        )
    ]


def build_knowledge_base(
    document: ParsedDocument,
    semantics_by_key: dict[str, SemanticExtractionRecord],
    cv_text: str,
) -> CareerKnowledgeBase:
    warnings = list(document.warnings)
    experiences = []
    skills_index: dict[str, Skill] = {}
    skill_ids: set[str] = set()
    themes_index: dict[str, CareerTheme] = {}
    theme_ids: set[str] = set()
    achievements = []
    achievement_counts: dict[str, int] = {}

    for parsed_experience in document.experiences:
        technologies = clean_strings(
            parsed_experience.technologies,
            canonical_technology,
        )
        technology_keys = {item.casefold() for item in technologies}
        responsibilities = []
        responsibility_descriptions = set()
        achievement_descriptions = set()

        for parsed_responsibility in parsed_experience.responsibilities:
            description_key = parsed_responsibility.description.casefold()

            if description_key in responsibility_descriptions:
                warnings.append(
                    "Duplicate responsibility ignored in "
                    f"{parsed_experience.id}: "
                    f"{parsed_responsibility.description}"
                )
                continue

            responsibility_descriptions.add(description_key)

            key = index_key(
                parsed_experience.id,
                parsed_responsibility.description,
            )
            record = semantics_by_key.get(key)

            if record is None:
                warnings.append(
                    f"No semantics for {parsed_responsibility.id}; "
                    "using empty enrichment."
                )
                semantics = SemanticExtraction()
            else:
                semantics = record.semantics

                if record.experience_id != parsed_experience.id:
                    warnings.append(
                        f"Semantics {record.experience_id} attached to "
                        f"{parsed_experience.id}."
                    )

            responsibility_skills = clean_strings(semantics.skills)
            responsibility_technologies = clean_strings(
                semantics.technologies,
                canonical_technology,
            )
            responsibility_themes = clean_strings(semantics.themes)
            responsibility_achievements = semantics.achievement

            responsibilities.append(
                Responsibility(
                    id=parsed_responsibility.id,
                    description=parsed_responsibility.description,
                    skills=responsibility_skills,
                    technologies=responsibility_technologies,
                    themes=responsibility_themes,
                    achievements=responsibility_achievements,
                    evidence=parsed_responsibility.evidence,
                )
            )

            for technology in responsibility_technologies:
                technology_key = technology.casefold()

                if technology_key in technology_keys:
                    continue

                technology_keys.add(technology_key)
                technologies.append(technology)

            for skill in responsibility_skills:
                add_skill(
                    skills_index,
                    skill_ids,
                    skill,
                    parsed_responsibility.evidence,
                )

            for theme in responsibility_themes:
                add_theme(
                    themes_index,
                    theme_ids,
                    theme,
                    parsed_responsibility.evidence,
                )

            for description in responsibility_achievements:
                achievement_key = description.casefold()

                if achievement_key in achievement_descriptions:
                    warnings.append(
                        "Duplicate achievement ignored in "
                        f"{parsed_experience.id}: {description}"
                    )
                    continue

                achievement_descriptions.add(achievement_key)

                index = achievement_counts.get(parsed_experience.id, 0) + 1
                achievement_counts[parsed_experience.id] = index

                achievements.append(
                    Achievement(
                        id=ids.achievement_id(parsed_experience.id, index),
                        experience_id=parsed_experience.id,
                        description=description,
                        source_responsibility_id=parsed_responsibility.id,
                        skills=responsibility_skills,
                        evidence=parsed_responsibility.evidence,
                    )
                )

        experiences.append(
            Experience(
                id=parsed_experience.id,
                company=parsed_experience.company,
                title=parsed_experience.title,
                start_date=parsed_experience.start_date,
                end_date=parsed_experience.end_date,
                location=parsed_experience.location,
                responsibilities=responsibilities,
                technologies=technologies,
                evidence=build_experience_evidence(
                    parsed_experience,
                    document.source_file,
                ),
            )
        )

    projects = [
        Project(
            id=project.id,
            name=project.name,
            description=project.description,
            technologies=clean_strings(
                project.technologies,
                canonical_technology,
            ),
            evidence=project.evidence,
        )
        for project in document.projects
    ]

    education = [
        Education(
            degree=item.degree,
            institution=item.institution,
            country=item.country,
            start_year=item.start_year,
            end_year=item.end_year,
            evidence=item.evidence,
        )
        for item in document.education
    ]

    certifications = [
        Certification(
            name=item.name,
            issuer=item.issuer,
            year=item.year,
            evidence=item.evidence,
        )
        for item in document.certifications
    ]

    return CareerKnowledgeBase(
        profile=build_profile(document, cv_text),
        experiences=experiences,
        skills=list(skills_index.values()),
        achievements=achievements,
        projects=projects,
        education=education,
        certifications=certifications,
        themes=list(themes_index.values()),
        source_file=document.source_file,
        warnings=warnings,
    )


def write_knowledge_base(
    knowledge_base: CareerKnowledgeBase,
    path: Path,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            knowledge_base.model_dump(mode="json"),
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Assemble the Career Knowledge Base.",
    )
    parser.add_argument(
        "--parsed",
        type=Path,
        default=config.PARSED_EXPERIENCES_PATH,
    )
    parser.add_argument(
        "--semantics",
        type=Path,
        default=config.SEMANTICS_NORMALIZED_PATH,
    )
    parser.add_argument(
        "--cv",
        type=Path,
        default=None,
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=config.KB_PATH,
    )
    return parser


def main() -> None:
    args = build_parser().parse_args()

    document = load_parsed_document(args.parsed)
    semantics, semantics_warnings = load_semantics(args.semantics)
    cv_path = resolve_cv_path(document, args.cv)
    cv_text = load_cv_text(cv_path)

    knowledge_base = build_knowledge_base(document, semantics, cv_text)
    knowledge_base.warnings = semantics_warnings + knowledge_base.warnings

    write_knowledge_base(knowledge_base, args.out)

    responsibility_count = sum(
        len(experience.responsibilities)
        for experience in knowledge_base.experiences
    )

    print(f"CV: {cv_path}")
    print(f"Candidate: {knowledge_base.profile.name}")
    print(f"Experiences: {len(knowledge_base.experiences)}")
    print(f"Responsibilities: {responsibility_count}")
    print(f"Skills: {len(knowledge_base.skills)}")
    print(f"Achievements: {len(knowledge_base.achievements)}")
    print(f"Themes: {len(knowledge_base.themes)}")
    print(f"Warnings: {len(knowledge_base.warnings)}")

    for warning in knowledge_base.warnings:
        print(f"  - {warning}")

    print(f"Written to: {args.out}")


if __name__ == "__main__":
    main()

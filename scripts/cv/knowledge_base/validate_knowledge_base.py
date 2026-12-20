import argparse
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
from normalize_semantics import TECHNOLOGY_NORMALIZATION, normalize_name
from schemas.career import CareerKnowledgeBase
from schemas.evidence import Evidence
from schemas.parsed import ParsedDocument
from schemas.segmentation import (
    ExperienceSpan,
    Segmentation,
    validate_segmentation as validate_segmentation_spans,
)

__all__ = [
    "collect_evidence",
    "load_cv_text",
    "load_knowledge_base",
    "load_parsed_document",
    "normalize_whitespace",
    "validate_knowledge_base",
]

PLACEHOLDER_NAMES = {"", "name", "john doe", "jane doe"}

EXPERIENCE_ID_PATTERN = re.compile(
    r"[a-z0-9]+(?:-[a-z0-9]+)*-(?:(?:19|20)\d{2}|unknown)(?:-\d+)?"
)
SKILL_ID_PATTERN = re.compile(r"skill-[a-z0-9]+(?:-[a-z0-9]+)*")
THEME_ID_PATTERN = re.compile(r"theme-[a-z0-9]+(?:-[a-z0-9]+)*")
PROJECT_ID_PATTERN = re.compile(r"project-[a-z0-9]+(?:-[a-z0-9]+)*")


def normalize_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def load_knowledge_base(path: Path) -> CareerKnowledgeBase:
    if not path.exists():
        raise FileNotFoundError(f"Knowledge base not found: {path}")

    try:
        return CareerKnowledgeBase.model_validate_json(
            path.read_text(encoding="utf-8")
        )
    except Exception as error:
        raise ValueError(f"Invalid knowledge base {path}: {error}") from error


def load_parsed_document(path: Path) -> ParsedDocument:
    if not path.exists():
        raise FileNotFoundError(f"Parsed experiences not found: {path}")

    try:
        return ParsedDocument.model_validate_json(
            path.read_text(encoding="utf-8")
        )
    except Exception as error:
        raise ValueError(f"Invalid parsed experiences {path}: {error}") from error


def load_cv_text(path: Path) -> str:
    if not path.exists():
        raise FileNotFoundError(f"Normalized CV not found: {path}")

    return path.read_text(encoding="utf-8")


def collect_evidence(
    knowledge_base: CareerKnowledgeBase,
) -> list[tuple[str, Evidence]]:
    items = []

    for experience in knowledge_base.experiences:
        for evidence in experience.evidence:
            items.append((f"experience {experience.id}", evidence))

        for responsibility in experience.responsibilities:
            for evidence in responsibility.evidence:
                items.append(
                    (f"responsibility {responsibility.id}", evidence)
                )

    for skill in knowledge_base.skills:
        for evidence in skill.evidence:
            items.append((f"skill {skill.id}", evidence))

    for theme in knowledge_base.themes:
        for evidence in theme.evidence:
            items.append((f"theme {theme.id}", evidence))

    for achievement in knowledge_base.achievements:
        for evidence in achievement.evidence:
            items.append((f"achievement {achievement.id}", evidence))

    for project in knowledge_base.projects:
        for evidence in project.evidence:
            items.append((f"project {project.id}", evidence))

    for index, education in enumerate(knowledge_base.education, start=1):
        for evidence in education.evidence:
            items.append((f"education #{index}", evidence))

    for index, certification in enumerate(
        knowledge_base.certifications,
        start=1,
    ):
        for evidence in certification.evidence:
            items.append((f"certification #{index}", evidence))

    return items


def validate_evidence(
    knowledge_base: CareerKnowledgeBase,
    cv_text: str,
    expected_source_file: str,
) -> list[str]:
    errors = []
    normalized_cv = normalize_whitespace(cv_text)

    for label, evidence in collect_evidence(knowledge_base):
        if evidence.source != "cv":
            errors.append(
                f"{label}: invalid evidence source {evidence.source!r}"
            )

        if evidence.source_file != expected_source_file:
            errors.append(
                f"{label}: source_file {evidence.source_file!r} "
                f"does not match {expected_source_file!r}"
            )

        if not evidence.original_text.strip():
            errors.append(f"{label}: evidence text is empty")
            continue

        if (
            normalize_whitespace(evidence.original_text)
            not in normalized_cv
        ):
            preview = normalize_whitespace(evidence.original_text)[:80]
            errors.append(
                f"{label}: evidence text was not found in the CV: "
                f"{preview!r}"
            )

    return errors


def validate_no_empty_evidence(
    knowledge_base: CareerKnowledgeBase,
) -> list[str]:
    errors = []

    for experience in knowledge_base.experiences:
        for responsibility in experience.responsibilities:
            if (
                responsibility.description.strip()
                and not responsibility.evidence
            ):
                errors.append(
                    f"responsibility {responsibility.id}: "
                    "content has no evidence"
                )

    for skill in knowledge_base.skills:
        if skill.name.strip() and not skill.evidence:
            errors.append(f"skill {skill.id}: content has no evidence")

    for achievement in knowledge_base.achievements:
        if achievement.description.strip() and not achievement.evidence:
            errors.append(
                f"achievement {achievement.id}: content has no evidence"
            )

    for theme in knowledge_base.themes:
        if theme.name.strip() and not theme.evidence:
            errors.append(f"theme {theme.id}: content has no evidence")

    return errors


def validate_ids(
    knowledge_base: CareerKnowledgeBase,
) -> list[str]:
    errors = []
    seen = {}
    experience_ids = {item.id for item in knowledge_base.experiences}

    def check(
        identifier: str,
        pattern: re.Pattern,
        label: str,
    ) -> None:
        if not identifier:
            errors.append(f"{label}: empty id")
            return

        if not pattern.fullmatch(identifier):
            errors.append(f"{label}: invalid id format {identifier!r}")

        if identifier in seen:
            errors.append(
                f"{label}: duplicate id {identifier!r} "
                f"(also used by {seen[identifier]})"
            )
            return

        seen[identifier] = label

    for experience in knowledge_base.experiences:
        check(experience.id, EXPERIENCE_ID_PATTERN, f"experience {experience.id}")

        responsibility_pattern = re.compile(
            rf"{re.escape(experience.id)}-r\d{{2}}"
        )
        achievement_pattern = re.compile(
            rf"{re.escape(experience.id)}-a\d{{2}}"
        )
        responsibility_ids = {item.id for item in experience.responsibilities}

        for responsibility in experience.responsibilities:
            check(
                responsibility.id,
                responsibility_pattern,
                f"responsibility {responsibility.id}",
            )

        for achievement in knowledge_base.achievements:
            if achievement.experience_id != experience.id:
                continue

            check(
                achievement.id,
                achievement_pattern,
                f"achievement {achievement.id}",
            )

            if achievement.source_responsibility_id is not None:
                if (
                    achievement.source_responsibility_id
                    not in responsibility_ids
                ):
                    errors.append(
                        f"achievement {achievement.id}: source responsibility "
                        f"{achievement.source_responsibility_id!r} does not "
                        f"belong to {experience.id}"
                    )

    for achievement in knowledge_base.achievements:
        if achievement.experience_id not in experience_ids:
            errors.append(
                f"achievement {achievement.id}: unknown experience "
                f"{achievement.experience_id!r}"
            )

    for skill in knowledge_base.skills:
        check(skill.id, SKILL_ID_PATTERN, f"skill {skill.id}")

    for theme in knowledge_base.themes:
        check(theme.id, THEME_ID_PATTERN, f"theme {theme.id}")

    for project in knowledge_base.projects:
        check(project.id, PROJECT_ID_PATTERN, f"project {project.id}")

    return errors


def validate_dates(
    knowledge_base: CareerKnowledgeBase,
) -> list[str]:
    errors = []

    for experience in knowledge_base.experiences:
        if not experience.start_date.strip():
            errors.append(f"experience {experience.id}: empty start_date")

        if (
            experience.end_date is not None
            and not experience.end_date.strip()
        ):
            errors.append(f"experience {experience.id}: empty end_date")

    return errors


def validate_duplicate_responsibilities(
    knowledge_base: CareerKnowledgeBase,
) -> list[str]:
    errors = []

    for experience in knowledge_base.experiences:
        seen = {}

        for responsibility in experience.responsibilities:
            key = normalize_whitespace(
                responsibility.description
            ).casefold()

            if key in seen:
                errors.append(
                    f"experience {experience.id}: duplicate responsibility "
                    f"{responsibility.id!r} matches {seen[key]!r}"
                )
                continue

            seen[key] = responsibility.id

    return errors


def validate_rollups(
    knowledge_base: CareerKnowledgeBase,
    parsed_document: ParsedDocument | None,
) -> list[str]:
    errors = []
    parsed_by_id = {
        item.id: item
        for item in (parsed_document.experiences if parsed_document else [])
    }
    skill_names = {skill.name.casefold() for skill in knowledge_base.skills}
    theme_names = {theme.name.casefold() for theme in knowledge_base.themes}

    for experience in knowledge_base.experiences:
        parsed_experience = parsed_by_id.get(experience.id)
        parsed_technologies = {
            normalize_name(item, TECHNOLOGY_NORMALIZATION).casefold()
            for item in (
                parsed_experience.technologies if parsed_experience else []
            )
        }
        responsibility_technologies = {
            item.casefold()
            for responsibility in experience.responsibilities
            for item in responsibility.technologies
        }

        for technology in experience.technologies:
            key = technology.casefold()

            if parsed_document is None:
                continue

            if (
                key not in responsibility_technologies
                and key not in parsed_technologies
            ):
                errors.append(
                    f"experience {experience.id}: technology {technology!r} "
                    "is not backed by a responsibility or the tech stack"
                )

        for responsibility in experience.responsibilities:
            for technology in responsibility.technologies:
                if technology.casefold() not in {
                    item.casefold() for item in experience.technologies
                }:
                    errors.append(
                        f"responsibility {responsibility.id}: technology "
                        f"{technology!r} is missing from the experience roll-up"
                    )

            for skill in responsibility.skills:
                if skill.casefold() not in skill_names:
                    errors.append(
                        f"responsibility {responsibility.id}: skill "
                        f"{skill!r} is missing from the KB roll-up"
                    )

            for theme in responsibility.themes:
                if theme.casefold() not in theme_names:
                    errors.append(
                        f"responsibility {responsibility.id}: theme "
                        f"{theme!r} is missing from the KB roll-up"
                    )

    for skill in knowledge_base.skills:
        backed = any(
            skill.name.casefold()
            in {item.casefold() for item in responsibility.skills}
            for experience in knowledge_base.experiences
            for responsibility in experience.responsibilities
        )

        if not backed:
            errors.append(
                f"skill {skill.id}: not backed by any responsibility"
            )

    for theme in knowledge_base.themes:
        backed = any(
            theme.name.casefold()
            in {item.casefold() for item in responsibility.themes}
            for experience in knowledge_base.experiences
            for responsibility in experience.responsibilities
        )

        if not backed:
            errors.append(
                f"theme {theme.id}: not backed by any responsibility"
            )

    for achievement in knowledge_base.achievements:
        experience = next(
            (
                item
                for item in knowledge_base.experiences
                if item.id == achievement.experience_id
            ),
            None,
        )

        if experience is None:
            continue

        responsibility = next(
            (
                item
                for item in experience.responsibilities
                if item.id == achievement.source_responsibility_id
            ),
            None,
        )

        if responsibility is None:
            continue

        if achievement.description.casefold() not in {
            item.casefold() for item in responsibility.achievements
        }:
            errors.append(
                f"achievement {achievement.id}: not backed by responsibility "
                f"{responsibility.id}"
            )

    return errors


def validate_profile(
    knowledge_base: CareerKnowledgeBase,
    cv_text: str,
) -> list[str]:
    errors = []
    name = knowledge_base.profile.name.strip()

    if name.casefold() in PLACEHOLDER_NAMES:
        errors.append(
            f"profile: name {knowledge_base.profile.name!r} is a placeholder"
        )

    first_line = next(
        (line.strip() for line in cv_text.splitlines() if line.strip()),
        "",
    )

    if first_line and name.casefold() != first_line.casefold():
        errors.append(
            f"profile: name {name!r} does not match the CV name line "
            f"{first_line!r}"
        )

    return errors


def validate_segmentation_integrity(
    knowledge_base: CareerKnowledgeBase,
    parsed_document: ParsedDocument,
    cv_text: str,
    expected_source_file: str,
) -> list[str]:
    errors = []
    lines = cv_text.splitlines()

    if parsed_document.source_file != expected_source_file:
        errors.append(
            "parsed experiences: source_file "
            f"{parsed_document.source_file!r} does not match "
            f"{expected_source_file!r}"
        )

    segmentation = Segmentation(
        candidate_name=parsed_document.candidate_name,
        sections=parsed_document.sections,
        experiences=[
            ExperienceSpan(
                start_line=item.start_line,
                end_line=item.end_line,
            )
            for item in parsed_document.experiences
        ],
    )
    errors.extend(
        f"segmentation: {error}"
        for error in validate_segmentation_spans(segmentation, len(lines))
    )

    for experience in parsed_document.experiences:
        expected_lines = experience.end_line - experience.start_line + 1

        if len(experience.raw_text.splitlines()) != expected_lines:
            errors.append(
                f"experience {experience.id}: raw_text line count "
                f"{len(experience.raw_text.splitlines())} != {expected_lines}"
            )

        normalized_raw_text = normalize_whitespace(experience.raw_text)

        for responsibility in experience.responsibilities:
            for evidence in responsibility.evidence:
                if (
                    normalize_whitespace(evidence.original_text)
                    not in normalized_raw_text
                ):
                    errors.append(
                        f"responsibility {responsibility.id}: evidence is "
                        f"outside experience {experience.id}"
                    )

    knowledge_base_ids = {
        item.id for item in knowledge_base.experiences
    }
    parsed_ids = {
        item.id for item in parsed_document.experiences
    }

    if knowledge_base_ids != parsed_ids:
        errors.append(
            "segmentation: KB experiences do not match parsed experiences "
            f"(only in KB: {sorted(knowledge_base_ids - parsed_ids)}, "
            f"only in parsed: {sorted(parsed_ids - knowledge_base_ids)})"
        )

    for parsed_experience in parsed_document.experiences:
        knowledge_base_experience = next(
            (
                item
                for item in knowledge_base.experiences
                if item.id == parsed_experience.id
            ),
            None,
        )

        if knowledge_base_experience is None:
            continue

        parsed_responsibility_ids = {
            item.id for item in parsed_experience.responsibilities
        }
        knowledge_base_responsibility_ids = {
            item.id
            for item in knowledge_base_experience.responsibilities
        }

        if parsed_responsibility_ids != knowledge_base_responsibility_ids:
            errors.append(
                f"experience {parsed_experience.id}: responsibility IDs "
                "do not match the parsed experiences"
            )

    return errors


def validate_knowledge_base(
    knowledge_base: CareerKnowledgeBase,
    cv_text: str,
    expected_source_file: str,
    parsed_document: ParsedDocument | None = None,
) -> list[str]:
    errors = []

    if knowledge_base.source_file != expected_source_file:
        errors.append(
            "knowledge base: source_file "
            f"{knowledge_base.source_file!r} does not match "
            f"{expected_source_file!r}"
        )

    errors.extend(
        validate_evidence(knowledge_base, cv_text, expected_source_file)
    )
    errors.extend(validate_no_empty_evidence(knowledge_base))
    errors.extend(validate_ids(knowledge_base))
    errors.extend(validate_dates(knowledge_base))
    errors.extend(validate_duplicate_responsibilities(knowledge_base))
    errors.extend(validate_rollups(knowledge_base, parsed_document))
    errors.extend(validate_profile(knowledge_base, cv_text))

    if parsed_document is not None:
        errors.extend(
            validate_segmentation_integrity(
                knowledge_base,
                parsed_document,
                cv_text,
                expected_source_file,
            )
        )

    return errors


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Validate the Career Knowledge Base.",
    )
    parser.add_argument(
        "--kb",
        type=Path,
        default=config.KB_PATH,
    )
    parser.add_argument(
        "--cv",
        type=Path,
        default=None,
    )
    parser.add_argument(
        "--parsed",
        type=Path,
        default=config.PARSED_EXPERIENCES_PATH,
    )
    parser.add_argument(
        "--skip-segmentation",
        action="store_true",
    )
    return parser


def main() -> None:
    args = build_parser().parse_args()

    try:
        knowledge_base = load_knowledge_base(args.kb)
    except (FileNotFoundError, ValueError) as error:
        print(f"Validation FAILED: {error}")
        raise SystemExit(1)

    cv_path = args.cv

    if cv_path is None:
        cv_path = config.RAW_DIR / (knowledge_base.source_file or "")
        if not cv_path.is_file():
            cv_path = config.CV_NORMALIZED_PATH

    if not cv_path.is_file():
        print(f"Validation FAILED: CV not found: {cv_path}")
        raise SystemExit(1)

    cv_text = load_cv_text(cv_path)
    parsed_document = None

    if not args.skip_segmentation:
        if args.parsed.is_file():
            try:
                parsed_document = load_parsed_document(args.parsed)
            except ValueError as error:
                print(f"Validation FAILED: {error}")
                raise SystemExit(1)
        else:
            print(
                "Note: parsed experiences not found at "
                f"{args.parsed}; segmentation checks skipped."
            )

    errors = validate_knowledge_base(
        knowledge_base,
        cv_text,
        cv_path.name,
        parsed_document,
    )

    if errors:
        print(f"Validation FAILED ({len(errors)} errors):")
        for error in errors:
            print(f"- {error}")
        raise SystemExit(1)

    print("Validation PASSED.")


if __name__ == "__main__":
    main()

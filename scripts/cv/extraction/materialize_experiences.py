"""Stage C2: materialize exact CV text from AI-located line spans.

AI locates boundaries (C1). Python slices the immutable normalized CV, assigns
stable IDs, attaches exact evidence, and parses fields deterministically.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
SCRIPTS_DIR = Path(__file__).resolve().parents[2]
for path in (PROJECT_ROOT, SCRIPTS_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import config
import ids
from schemas.evidence import Evidence
from schemas.parsed import (
    ParsedCertification,
    ParsedDocument,
    ParsedEducation,
    ParsedExperience,
    ParsedProject,
    ParsedResponsibility,
    TechnologyGroup,
)
from schemas.segmentation import (
    ExperienceSpan,
    SectionSpan,
    Segmentation,
    validate_segmentation,
)

import fallback_parsing as fallback

BULLET_PATTERN = re.compile(
    r"^\s*(?:[•●▪◦‣∙·*+\-–—]|\d{1,2}[.)])\s+"
)
TECH_STACK_PATTERN = re.compile(
    r"^\s*(?:tech(?:nology|nologies)?\s*stack|stack)\s*[:\-–]",
    re.IGNORECASE,
)


class SegmentationValidationError(ValueError):
    def __init__(self, errors: list[str]):
        self.errors = errors
        super().__init__("Invalid segmentation:\n" + "\n".join(errors))


def is_bullet(line: str) -> bool:
    return bool(BULLET_PATTERN.match(line))


def strip_bullet(line: str) -> str:
    return BULLET_PATTERN.sub("", line, count=1).strip()


def is_tech_stack(line: str) -> bool:
    return bool(TECH_STACK_PATTERN.match(strip_bullet(line)))


def section_content(span: SectionSpan | None, lines: list[str]) -> list[str]:
    if span is None:
        return []

    content = lines[span.start_line - 1 : span.end_line]

    if content and content[0].strip().casefold() == span.label.strip().casefold():
        content = content[1:]

    return content


def generic_split_responsibilities(raw_text: str) -> list[dict]:
    blocks: list[list[str]] = []
    current: list[str] | None = None

    for line in raw_text.splitlines():
        text = line.strip()

        if not text:
            continue

        if is_bullet(text):
            if is_tech_stack(text):
                if current:
                    blocks.append(current)
                    current = None
                continue

            if current:
                blocks.append(current)

            current = [line]
        elif current is not None:
            if is_tech_stack(text):
                blocks.append(current)
                current = None
                continue

            current.append(line)

    if current:
        blocks.append(current)

    results = []

    for block in blocks:
        first = strip_bullet(block[0])
        description = " ".join(
            [first] + [line.strip() for line in block[1:]]
        ).strip()

        if description:
            results.append(
                {
                    "description": description,
                    "original_text": "\n".join(block),
                }
            )

    return results


def split_responsibilities(raw_text: str) -> tuple[list[dict], str]:
    blocks = generic_split_responsibilities(raw_text)

    if blocks:
        return blocks, "generic"

    blocks = fallback.split_responsibilities_legacy(raw_text)

    if blocks:
        return blocks, "legacy"

    return [], "none"


def extract_entry_technologies(raw_text: str) -> list[str]:
    for line in raw_text.splitlines():
        text = line.strip()

        if not is_tech_stack(text):
            continue

        body = strip_bullet(text)
        _label, separator, rest = body.partition(":")

        if not separator:
            continue

        return [item.strip() for item in rest.split(",") if item.strip()]

    return []


def _candidate_in_text(value: str | None, haystack: str) -> str | None:
    if not value:
        return None

    value = value.strip()

    if value and value.casefold() in haystack.casefold():
        return value

    return None


def _candidate_date(value: str | None, header: str) -> str | None:
    if not value:
        return None

    value = value.strip()

    if value.casefold() == "present":
        return value if "present" in header.casefold() else None

    year = ids.extract_year(value)

    if year == "unknown" or year not in header:
        return None

    return value


_LOCATION_SEPARATORS = "·•|,;:-–—"


def find_date_line(lines: list[str]) -> tuple[int, str, re.Match[str]] | None:
    """Return the first non-bullet line containing a date range.

    Experience headers are not always on the first line: some CVs place the
    title/company on one line and the date range (often followed by the
    location) on the next.
    """

    for index, line in enumerate(lines):
        text = line.strip()

        if not text:
            continue

        if is_bullet(text):
            break

        match = fallback.DATE_RANGE_PATTERN.search(text)

        if match:
            return index, text, match

    return None


def location_from_date_line(
    date_line: str,
    match: re.Match[str],
) -> str | None:
    remainder = date_line[match.end() :].strip()
    remainder = remainder.lstrip(_LOCATION_SEPARATORS).strip()

    return remainder or None


def resolve_fields(
    raw_text: str,
    span: ExperienceSpan,
) -> tuple[dict, dict[str, str], str | None]:
    lines = raw_text.splitlines()
    header = lines[0].strip() if lines else ""
    date_line_info = find_date_line(lines)
    date_index = date_line_info[0] if date_line_info else 0
    date_line = date_line_info[1] if date_line_info else header
    date_match = date_line_info[2] if date_line_info else None
    fields: dict = {}
    sources: dict[str, str] = {}

    try:
        start_date, end_date = fallback.extract_date_range(date_line)
        fields["start_date"] = start_date
        fields["end_date"] = end_date
        sources["start_date"] = "deterministic"
        sources["end_date"] = "deterministic"
    except ValueError:
        start_date = _candidate_date(span.start_date, date_line)
        end_date = _candidate_date(span.end_date, date_line)
        fields["start_date"] = start_date or ""
        fields["end_date"] = end_date
        sources["start_date"] = "ai" if start_date else "missing"
        sources["end_date"] = "ai" if end_date else "missing"

    location = (
        location_from_date_line(date_line, date_match)
        if date_match is not None
        else None
    )
    location_source = "deterministic" if location else "missing"

    if location is None:
        location_index = date_index + 1

        if location_index < len(lines):
            candidate = lines[location_index].strip()

            if (
                candidate
                and not is_bullet(candidate)
                and not fallback.DATE_RANGE_PATTERN.search(candidate)
            ):
                location = candidate
                location_source = "deterministic"

    if location is None:
        location = _candidate_in_text(span.location, raw_text)

        if location:
            location_source = "ai"

    fields["location"] = location
    sources["location"] = location_source

    try:
        company_description = fallback.extract_company_description(lines)
    except ValueError:
        company_description = None

    title = None
    company = None

    if company_description:
        try:
            prefix = fallback.extract_header_prefix(header)
            title, company = fallback.extract_company_from_description(
                prefix,
                company_description,
            )
            sources["title"] = "deterministic"
            sources["company"] = "deterministic"
        except ValueError:
            pass

    if not company:
        company = _candidate_in_text(span.company, header) or _candidate_in_text(
            span.company, raw_text
        )
        sources["company"] = "ai" if company else "missing"

    if not title:
        title = _candidate_in_text(span.title, header) or _candidate_in_text(
            span.title, raw_text
        )
        sources["title"] = "ai" if title else "missing"

    fields["title"] = title or ""
    fields["company"] = company or ""

    return fields, sources, company_description


def materialize_experience(
    span: ExperienceSpan,
    lines: list[str],
    source_file: str,
    experience_section: SectionSpan | None,
    taken_ids: set[str],
) -> ParsedExperience:
    raw_text = "\n".join(lines[span.start_line - 1 : span.end_line])
    fields, field_sources, company_description = resolve_fields(raw_text, span)

    experience_identifier = ids.experience_id(
        fields["company"] or "unknown-company",
        fields["start_date"],
        taken_ids,
    )
    taken_ids.add(experience_identifier)

    section_label = span.section_label or (
        experience_section.label if experience_section else None
    )

    blocks, split_source = split_responsibilities(raw_text)

    responsibilities = []

    for index, block in enumerate(blocks, start=1):
        responsibilities.append(
            ParsedResponsibility(
                id=ids.responsibility_id(experience_identifier, index),
                description=block["description"],
                evidence=[
                    Evidence(
                        source="cv",
                        source_file=source_file,
                        section=section_label,
                        original_text=block["original_text"],
                    )
                ],
            )
        )

    field_sources["responsibilities"] = split_source

    return ParsedExperience(
        id=experience_identifier,
        title=fields["title"],
        company=fields["company"],
        start_date=fields["start_date"],
        end_date=fields["end_date"],
        location=fields["location"],
        section_label=section_label,
        company_description=company_description,
        start_line=span.start_line,
        end_line=span.end_line,
        raw_text=raw_text,
        responsibilities=responsibilities,
        technologies=extract_entry_technologies(raw_text),
        field_sources=field_sources,
    )


def materialize_education(
    span: SectionSpan | None,
    lines: list[str],
    source_file: str,
) -> list[ParsedEducation]:
    results = []

    for line in section_content(span, lines):
        text = line.strip()

        if not text:
            continue

        body = strip_bullet(text)

        if not body:
            continue

        years = [
            int(match.group(0))
            for match in re.finditer(r"\b(?:19|20)\d{2}\b", body)
        ]

        clean = re.sub(r"[\s,.;\-–—]*\b(?:19|20)\d{2}\b", "", body)
        clean = clean.strip(" ,.;-–—")
        parts = [part.strip(" .;") for part in clean.split(",") if part.strip(" .;")]

        degree = parts[0] if parts else clean
        institution = parts[1] if len(parts) > 1 else ""
        country = parts[2] if len(parts) > 2 else None

        results.append(
            ParsedEducation(
                degree=degree,
                institution=institution,
                country=country,
                start_year=years[0] if years else None,
                end_year=years[1] if len(years) > 1 else None,
                evidence=[
                    Evidence(
                        source="cv",
                        source_file=source_file,
                        section=span.label if span else None,
                        original_text=line,
                    )
                ],
            )
        )

    return results


def materialize_certifications(
    span: SectionSpan | None,
    lines: list[str],
    source_file: str,
) -> list[ParsedCertification]:
    results = []

    for line in section_content(span, lines):
        text = line.strip()

        if not text:
            continue

        body = strip_bullet(text)

        if not body:
            continue

        year_match = re.search(r"\b(19|20)\d{2}\b\s*$", body)
        year = int(year_match.group(0)) if year_match else None

        without_year = re.sub(
            r"\s*\b(19|20)\d{2}\b\s*$",
            "",
            body,
        ).strip(" ,.;-–—")

        if " by " in without_year:
            name, issuer = without_year.rsplit(" by ", 1)
        else:
            name, issuer = without_year, ""

        results.append(
            ParsedCertification(
                name=name.strip(),
                issuer=issuer.strip(),
                year=year,
                evidence=[
                    Evidence(
                        source="cv",
                        source_file=source_file,
                        section=span.label if span else None,
                        original_text=line,
                    )
                ],
            )
        )

    return results


def materialize_projects(
    span: SectionSpan | None,
    lines: list[str],
    source_file: str,
) -> list[ParsedProject]:
    if span is None:
        return []

    projects: list[dict] = []
    current: dict | None = None

    def append_content(project: dict, text: str, line: str) -> None:
        project["lines"].append(line)

        if is_tech_stack(text):
            body = strip_bullet(text)
            _label, _separator, rest = body.partition(":")
            project["technologies"] = [
                item.strip() for item in rest.split(",") if item.strip()
            ]
        else:
            project["description"].append(strip_bullet(text))

    for line in section_content(span, lines):
        text = line.strip()

        if not text:
            continue

        if is_bullet(text):
            if (
                current
                and not current["name_is_bullet"]
                and not current["description"]
                and not current["technologies"]
            ):
                append_content(current, text, line)
                continue

            if current:
                projects.append(current)

            current = {
                "name": strip_bullet(text),
                "name_is_bullet": True,
                "lines": [line],
                "description": [],
                "technologies": [],
            }
        elif current is None:
            current = {
                "name": strip_bullet(text),
                "name_is_bullet": False,
                "lines": [line],
                "description": [],
                "technologies": [],
            }
        else:
            append_content(current, text, line)

    if current:
        projects.append(current)

    return [
        ParsedProject(
            id=ids.project_id(project["name"]),
            name=project["name"],
            description=" ".join(project["description"]),
            technologies=project["technologies"],
            evidence=[
                Evidence(
                    source="cv",
                    source_file=source_file,
                    section=span.label,
                    original_text="\n".join(project["lines"]),
                )
            ],
        )
        for project in projects
        if project["name"]
    ]


def materialize_technologies(
    span: SectionSpan | None,
    lines: list[str],
    source_file: str,
) -> tuple[list[TechnologyGroup], list[str]]:
    groups = []
    all_items: list[str] = []

    for line in section_content(span, lines):
        text = line.strip()

        if not text:
            continue

        body = strip_bullet(text)

        if not body:
            continue

        if ":" in body:
            label, items_text = body.split(":", 1)
        else:
            label, items_text = "Technologies", body

        items = [item.strip() for item in items_text.split(",") if item.strip()]

        groups.append(
            TechnologyGroup(
                label=label.strip(),
                items=items,
                evidence=[
                    Evidence(
                        source="cv",
                        source_file=source_file,
                        section=span.label if span else None,
                        original_text=line,
                    )
                ],
            )
        )

        for item in items:
            if item not in all_items:
                all_items.append(item)

    return groups, all_items


def materialize_document(
    segmentation: Segmentation,
    cv_text: str,
) -> ParsedDocument:
    lines = cv_text.splitlines()

    errors = validate_segmentation(segmentation, len(lines))

    if errors:
        raise SegmentationValidationError(errors)

    source_file = segmentation.source_file or config.CV_NORMALIZED_PATH.name
    sections_by_kind = {section.kind: section for section in segmentation.sections}
    experience_section = sections_by_kind.get("experience")

    taken_ids: set[str] = set()
    experiences = [
        materialize_experience(
            span,
            lines,
            source_file,
            experience_section,
            taken_ids,
        )
        for span in segmentation.experiences
    ]

    education = materialize_education(
        sections_by_kind.get("education"),
        lines,
        source_file,
    )
    certifications = materialize_certifications(
        sections_by_kind.get("certifications"),
        lines,
        source_file,
    )
    projects = materialize_projects(
        sections_by_kind.get("projects"),
        lines,
        source_file,
    )
    technology_groups, technologies = materialize_technologies(
        sections_by_kind.get("technologies"),
        lines,
        source_file,
    )

    return ParsedDocument(
        source_file=source_file,
        candidate_name=segmentation.candidate_name,
        path_used=segmentation.path_used,
        fallback_reason=segmentation.fallback_reason,
        warnings=segmentation.warnings,
        sections=segmentation.sections,
        experiences=experiences,
        education=education,
        certifications=certifications,
        projects=projects,
        technology_groups=technology_groups,
        technologies=technologies,
    )


def load_segmentation(path: Path) -> Segmentation:
    if not path.exists():
        raise FileNotFoundError(
            f"Segmentation file not found: {path}. Run stage C1 first."
        )

    return Segmentation.model_validate_json(path.read_text(encoding="utf-8"))


def load_cv_text(path: Path) -> str:
    if not path.exists():
        raise FileNotFoundError(f"Normalized CV not found: {path}")

    return path.read_text(encoding="utf-8")


def resolve_cv_path(segmentation: Segmentation, explicit: Path | None) -> Path:
    if explicit is not None:
        return explicit

    if segmentation.source_file:
        candidate = config.RAW_DIR / segmentation.source_file

        if candidate.exists():
            return candidate

    return config.CV_NORMALIZED_PATH


def write_document(document: ParsedDocument, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            document.model_dump(mode="json"),
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Materialize exact CV text from AI-located line spans."
    )
    parser.add_argument(
        "--segments",
        type=Path,
        default=config.SEGMENTS_PATH,
        help="Segmentation JSON produced by stage C1.",
    )
    parser.add_argument(
        "--cv",
        type=Path,
        default=None,
        help="Normalized CV file (defaults to the segmentation source_file).",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=config.PARSED_EXPERIENCES_PATH,
        help="Where to write parsed experiences.",
    )
    return parser


def main() -> None:
    args = build_parser().parse_args()

    segmentation = load_segmentation(args.segments)
    cv_path = resolve_cv_path(segmentation, args.cv)
    cv_text = load_cv_text(cv_path)

    document = materialize_document(segmentation, cv_text)
    write_document(document, args.out)

    total_responsibilities = sum(
        len(experience.responsibilities) for experience in document.experiences
    )

    print(f"CV: {cv_path}")
    print(f"Candidate: {document.candidate_name}")
    print(f"Path used: {document.path_used}")
    print(f"Experiences: {len(document.experiences)}")
    print(f"Responsibilities: {total_responsibilities}")
    print(f"Education: {len(document.education)}")
    print(f"Certifications: {len(document.certifications)}")
    print(f"Projects: {len(document.projects)}")
    print(f"Technologies: {len(document.technologies)}")
    print(f"Written to: {args.out}")


if __name__ == "__main__":
    main()

"""Deterministic fallbacks for the known CV template.

Used only when AI segmentation is unavailable or invalid. The primary path
(C1/C2) does not depend on the hardcoded anchors or the ``●`` marker in this
module.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
SCRIPTS_DIR = Path(__file__).resolve().parents[2]
for path in (PROJECT_ROOT, SCRIPTS_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from schemas.segmentation import ExperienceSpan, SectionSpan, Segmentation

MONTHS = (
    "January|February|March|April|May|June|July|August|"
    "September|October|November|December|"
    "Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sept|Sep|Oct|Nov|Dec"
)

DATE_TOKEN = (
    rf"(?:{MONTHS})\s+\d{{4}}"
    r"|\d{1,2}/\d{4}"
    r"|\d{4}-\d{1,2}"
    r"|\d{4}"
)

DATE_RANGE_PATTERN = re.compile(
    rf"(?P<start>{DATE_TOKEN})"
    rf"\s*(?:–|-|—|to|until)\s*"
    rf"(?P<end>Present|Current|{DATE_TOKEN})"
    rf"(?!\w)",
    re.IGNORECASE,
)

GENERIC_BULLET_PATTERN = re.compile(
    r"^\s*(?:[•●▪◦‣∙·*+\-–—]|\d{1,2}[.)])\s+"
)

SECTION_ANCHORS = (
    ("Professional Summary", "summary"),
    ("Summary", "summary"),
    ("Professional Experience", "experience"),
    ("Work Experience", "experience"),
    ("Work History", "experience"),
    ("Employment History", "experience"),
    ("Experience", "experience"),
    ("Technologies and Languages", "technologies"),
    ("Technical Skills", "technologies"),
    ("Technologies", "technologies"),
    ("Skills", "technologies"),
    ("Education and Certifications", "education"),
    ("Education", "education"),
    ("Certifications", "certifications"),
    ("Projects", "projects"),
    ("Project Experience", "projects"),
)


def extract_date_range(header: str) -> tuple[str, str]:
    match = DATE_RANGE_PATTERN.search(header)

    if not match:
        raise ValueError(f"Could not extract date range from header: {header}")

    return match.group("start"), match.group("end")


def is_experience_header(line: str) -> bool:
    text = line.strip()

    if not text or text.endswith("."):
        return False

    if GENERIC_BULLET_PATTERN.match(text):
        return False

    return bool(DATE_RANGE_PATTERN.search(text))


def extract_header_prefix(header: str) -> str:
    match = DATE_RANGE_PATTERN.search(header)

    if not match:
        raise ValueError(f"Could not find date range in header: {header}")

    return header[: match.start()].strip()


def extract_location(lines: list[str]) -> str:
    if len(lines) < 2:
        raise ValueError("Experience block does not contain a location line.")

    location = lines[1].strip()

    if not location or GENERIC_BULLET_PATTERN.match(location):
        raise ValueError("Experience location is empty or is a bullet.")

    return location


def extract_company_description(lines: list[str]) -> str:
    description_lines = []

    for line in lines[2:]:
        text = line.strip()

        if not text:
            continue

        if GENERIC_BULLET_PATTERN.match(text):
            break

        description_lines.append(text)

    if not description_lines:
        raise ValueError(
            "Could not find company description before responsibilities."
        )

    return " ".join(description_lines)


def extract_company_from_description(
    header_prefix: str,
    company_description: str,
) -> tuple[str, str]:
    match = re.match(
        r"(?P<company>.+?)\s+is\b",
        company_description,
        re.IGNORECASE,
    )

    if not match:
        raise ValueError(
            f"Could not infer company from description: {company_description}"
        )

    company_candidate = match.group("company").strip()

    candidate_words = re.findall(r"[A-Za-z0-9.&'-]+", company_candidate)

    if not candidate_words:
        raise ValueError(f"Company candidate is empty: {company_candidate}")

    company_match = None

    for count in range(len(candidate_words), 0, -1):
        candidate = " ".join(candidate_words[:count])
        match = re.search(
            rf"\b{re.escape(candidate)}\b",
            header_prefix,
            re.IGNORECASE,
        )

        if match:
            company_match = match
            break

    if company_match is None:
        raise ValueError(
            f"Could not locate company '{company_candidate}' "
            f"in header: {header_prefix}"
        )

    company_start = company_match.start()

    prefix_match = re.search(
        r"\bPT\s*$",
        header_prefix[:company_start],
        re.IGNORECASE,
    )

    if prefix_match:
        company_start = prefix_match.start()

    company = header_prefix[company_start:].strip()
    title = header_prefix[:company_start].strip()

    if not title:
        raise ValueError(f"Could not extract title from header: {header_prefix}")

    if not company:
        raise ValueError(f"Could not extract company from header: {header_prefix}")

    return title, company


def split_responsibilities_legacy(raw_text: str) -> list[dict]:
    blocks: list[list[str]] = []
    current: list[str] | None = None

    for line in raw_text.splitlines():
        text = line.strip()

        if not text:
            continue

        if text.startswith("●"):
            if text.casefold().startswith("● tech stack"):
                if current:
                    blocks.append(current)
                    current = None
                continue

            if current:
                blocks.append(current)

            current = [line]
        elif current is not None:
            current.append(line)

    if current:
        blocks.append(current)

    results = []

    for block in blocks:
        first = block[0].strip()
        first = first[1:].strip() if first.startswith("●") else first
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


def detect_candidate_name(cv_text: str) -> str:
    for line in cv_text.splitlines():
        text = line.strip()
        if text:
            return text

    raise ValueError("CV is empty; cannot detect a candidate name.")


def build_fallback_segmentation(
    cv_text: str,
    reason: str | None = None,
) -> Segmentation:
    lines = cv_text.splitlines()
    line_count = len(lines)

    anchors: list[tuple[int, str, str]] = []

    for label, kind in SECTION_ANCHORS:
        for index, line in enumerate(lines):
            if line.strip().casefold() == label.casefold():
                anchors.append((index, label, kind))
                break

    anchors.sort(key=lambda item: item[0])

    sections: list[SectionSpan] = []

    if anchors and anchors[0][0] > 0:
        sections.append(
            SectionSpan(
                label="Header",
                kind="header",
                start_line=1,
                end_line=anchors[0][0],
            )
        )

    for position, (index, label, kind) in enumerate(anchors):
        start_line = index + 1

        if position + 1 < len(anchors):
            end_line = anchors[position + 1][0]
        else:
            end_line = line_count

        sections.append(
            SectionSpan(
                label=label,
                kind=kind,
                start_line=start_line,
                end_line=end_line,
            )
        )

    experiences: list[ExperienceSpan] = []

    experience_anchor = next(
        (entry for entry in anchors if entry[2] == "experience"),
        None,
    )

    if experience_anchor is not None:
        experience_index = experience_anchor[0]
        next_anchor_index = line_count

        for index, _label, _kind in anchors:
            if index > experience_index:
                next_anchor_index = index
                break

        header_indices = [
            index
            for index in range(experience_index + 1, next_anchor_index)
            if is_experience_header(lines[index])
        ]

        for position, header_index in enumerate(header_indices):
            start_line = header_index + 1

            if position + 1 < len(header_indices):
                end_line = header_indices[position + 1]
            else:
                end_line = next_anchor_index

            start_date, end_date = extract_date_range(lines[header_index])

            experiences.append(
                ExperienceSpan(
                    start_line=start_line,
                    end_line=end_line,
                    header_line=start_line,
                    start_date=start_date,
                    end_date=end_date,
                    section_label=experience_anchor[1],
                )
            )

    return Segmentation(
        candidate_name=detect_candidate_name(cv_text),
        sections=sections,
        experiences=experiences,
        source_file=Path("cv_normalized.txt").name,
        path_used="fallback",
        fallback_reason=reason or "deterministic fallback",
    )

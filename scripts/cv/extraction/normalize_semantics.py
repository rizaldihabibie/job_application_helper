import json
import sys
from collections import Counter
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[3]
SCRIPTS_DIR = Path(__file__).resolve().parents[2]
for path in (PROJECT_ROOT, SCRIPTS_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from schemas.semantic import coerce_achievement_list

INPUT_FILE = PROJECT_ROOT / "data/processed/semantic_extractions.json"
OUTPUT_FILE = PROJECT_ROOT / "data/processed/semantic_extractions_normalized.json"


# ---------------------------------------------------------------------------
# Technology normalization
# ---------------------------------------------------------------------------
# These mappings represent equivalent names for the same technology or
# platform. They are safe canonicalization rules.
#
# Do NOT use this mapping to turn one semantic concept into another concept.
# For example:
#
#   "Selfie Verification" -> "Identity & Access Management"
#
# would be classification, not normalization, and therefore does not belong
# here.
# ---------------------------------------------------------------------------

TECHNOLOGY_NORMALIZATION = {
    "SpringBoot": "Spring Boot",
    "Springboot": "Spring Boot",
    "OAuth2 Implementation": "OAuth2",
    "OAuth 2": "OAuth2",
    "WSO2 IS": "WSO2 Identity Server",
}


# ---------------------------------------------------------------------------
# Technologies that are actually broader concepts/domains/themes.
#
# If the LLM places one of these under `technologies`, move it to `themes`.
# The original concept is preserved; only its category changes.
# ---------------------------------------------------------------------------

TECHNOLOGY_TO_THEME = {
    "Data Lake",
    "IoT",
    "MSISDN",
    "Biometric Authentication",
}


# ---------------------------------------------------------------------------
# Contextual technologies
#
# These may be technically valid terms, but are too contextual to be useful
# as reusable technologies in the Career KB.
#
# We remove them rather than trying to replace them with another technology.
# The supporting responsibility/evidence remains untouched.
# ---------------------------------------------------------------------------

CONTEXTUAL_TECHNOLOGIES = {
    "Apollo widgets",
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def normalize_name(value: str, mapping: dict[str, str]) -> str:
    """Return the canonical name for a value."""
    value = value.strip()
    return mapping.get(value, value)


def add_unique(
    items: list[str],
    value: str,
    duplicate_counter: Counter,
) -> None:
    """Add a non-empty value while preventing duplicates."""
    if not value:
        return

    if value in items:
        duplicate_counter[value] += 1
        return

    items.append(value)


def normalize_string_list(
    values,
    mapping: dict[str, str],
    duplicate_counter: Counter,
) -> list[str]:
    """
    Normalize and deduplicate a list of strings.

    Values that are not strings are ignored. This is intentionally
    conservative; validation will separately report malformed data.
    """
    normalized = []

    if not isinstance(values, list):
        return normalized

    for value in values:
        if not isinstance(value, str):
            continue

        normalized_value = normalize_name(value, mapping)

        add_unique(
            normalized,
            normalized_value,
            duplicate_counter,
        )

    return normalized


# ---------------------------------------------------------------------------
# Semantic normalization
# ---------------------------------------------------------------------------

def normalize_item(
    item: dict,
    statistics: dict,
) -> dict:
    """
    Normalize one semantic extraction.

    The input item is never modified in-place. A new top-level item and
    semantic structure are created.
    """

    normalized = dict(item)

    semantic_data = item.get("semantics", {})

    if not isinstance(semantic_data, dict):
        normalized["semantics"] = semantic_data
        return normalized

    # -----------------------------------------------------------------------
    # Skills
    # -----------------------------------------------------------------------

    normalized_skills = normalize_string_list(
        semantic_data.get("skills", []),
        {},
        statistics["duplicate_skills"],
    )

    # -----------------------------------------------------------------------
    # Existing themes
    # -----------------------------------------------------------------------

    normalized_themes = normalize_string_list(
        semantic_data.get("themes", []),
        {},
        statistics["duplicate_themes"],
    )

    # -----------------------------------------------------------------------
    # Technologies
    # -----------------------------------------------------------------------

    normalized_technologies = []

    technologies = semantic_data.get("technologies", [])

    if isinstance(technologies, list):
        for technology in technologies:
            if not isinstance(technology, str):
                continue

            technology = technology.strip()

            if not technology:
                continue

            # ---------------------------------------------------------------
            # Technology → theme
            # ---------------------------------------------------------------

            if technology in TECHNOLOGY_TO_THEME:
                add_unique(
                    normalized_themes,
                    technology,
                    statistics["duplicate_themes"],
                )

                statistics["moved_to_themes"][technology] += 1
                continue

            # ---------------------------------------------------------------
            # Remove contextual technology
            # ---------------------------------------------------------------

            if technology in CONTEXTUAL_TECHNOLOGIES:
                statistics["removed_contextual_technologies"][
                    technology
                ] += 1
                continue

            # ---------------------------------------------------------------
            # Canonical technology name
            # ---------------------------------------------------------------

            normalized_technology = normalize_name(
                technology,
                TECHNOLOGY_NORMALIZATION,
            )

            if normalized_technology != technology:
                statistics["technology_normalizations"][
                    f"{technology} -> {normalized_technology}"
                ] += 1

            add_unique(
                normalized_technologies,
                normalized_technology,
                statistics["duplicate_technologies"],
            )

    # -----------------------------------------------------------------------
    # Achievement
    # -----------------------------------------------------------------------
    # Achievement is semantic content rather than a controlled vocabulary.
    # R5 requires it to be a list of strings end-to-end.
    # -----------------------------------------------------------------------

    raw_achievement = semantic_data.get("achievement")
    achievement = coerce_achievement_list(raw_achievement)

    if not isinstance(raw_achievement, list):
        statistics["achievement_coercions"][
            type(raw_achievement).__name__
        ] += 1

    # -----------------------------------------------------------------------
    # Build a new semantic object.
    # -----------------------------------------------------------------------

    normalized["semantics"] = {
        "skills": normalized_skills,
        "technologies": normalized_technologies,
        "achievement": achievement,
        "themes": normalized_themes,
    }

    return normalized


# ---------------------------------------------------------------------------
# Statistics
# ---------------------------------------------------------------------------

def create_statistics() -> dict:
    return {
        "technology_normalizations": Counter(),
        "moved_to_themes": Counter(),
        "removed_contextual_technologies": Counter(),
        "duplicate_skills": Counter(),
        "duplicate_technologies": Counter(),
        "duplicate_themes": Counter(),
        "achievement_coercions": Counter(),
    }


def print_counter(
    title: str,
    counter: Counter,
) -> None:
    if not counter:
        return

    print(f"\n{title}:")

    for key, count in counter.items():
        print(f"  {key}: {count}")


def print_statistics(
    statistics: dict,
    record_count: int,
) -> None:
    print()
    print(f"Normalized {record_count} semantic extractions")

    print_counter(
        "Technology normalizations",
        statistics["technology_normalizations"],
    )

    print_counter(
        "Moved to themes",
        statistics["moved_to_themes"],
    )

    print_counter(
        "Removed contextual technologies",
        statistics["removed_contextual_technologies"],
    )

    print_counter(
        "Duplicate skills removed",
        statistics["duplicate_skills"],
    )

    print_counter(
        "Duplicate technologies removed",
        statistics["duplicate_technologies"],
    )

    print_counter(
        "Duplicate themes removed",
        statistics["duplicate_themes"],
    )

    print_counter(
        "Achievement coercions",
        statistics["achievement_coercions"],
    )

    print()
    print(f"Output: {OUTPUT_FILE}")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    if not INPUT_FILE.exists():
        raise FileNotFoundError(
            f"Input file not found: {INPUT_FILE}"
        )

    with INPUT_FILE.open("r", encoding="utf-8") as file:
        data = json.load(file)

    if not isinstance(data, list):
        raise ValueError(
            "Expected semantic extraction input to be a JSON array."
        )

    statistics = create_statistics()

    normalized_data = []

    for item in data:
        if not isinstance(item, dict):
            raise ValueError(
                "Expected every semantic extraction record to be a JSON object."
            )

        normalized_item = normalize_item(
            item,
            statistics,
        )

        normalized_data.append(normalized_item)

    OUTPUT_FILE.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with OUTPUT_FILE.open("w", encoding="utf-8") as file:
        json.dump(
            normalized_data,
            file,
            indent=2,
            ensure_ascii=False,
        )
        file.write("\n")

    print_statistics(
        statistics,
        len(normalized_data),
    )


if __name__ == "__main__":
    main()
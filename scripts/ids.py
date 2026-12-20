"""Stable, reproducible identifier generation for the career knowledge base."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable


def slugify(text: str) -> str:
    """Return a lowercase ASCII slug with single hyphens."""
    normalized = unicodedata.normalize("NFKD", text)
    ascii_text = normalized.encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", ascii_text).strip("-").lower()
    return slug


def extract_year(date_text: str | None) -> str:
    """Return the first four-digit year in ``date_text``, or ``"unknown"``."""
    if not date_text:
        return "unknown"

    match = re.search(r"(19|20)\d{2}", date_text)
    return match.group(0) if match else "unknown"


def unique_id(base: str, taken: Iterable[str]) -> str:
    """Return ``base``, or ``base-2``, ``base-3``, ... if already taken."""
    taken = set(taken)

    if base not in taken:
        return base

    suffix = 2
    while f"{base}-{suffix}" in taken:
        suffix += 1

    return f"{base}-{suffix}"


def experience_id(
    company: str,
    start_date: str | None,
    taken: Iterable[str] | None = None,
) -> str:
    base = f"{slugify(company)}-{extract_year(start_date)}"
    return unique_id(base, taken or ())


def responsibility_id(experience: str, index: int) -> str:
    return f"{experience}-r{index:02d}"


def achievement_id(experience: str, index: int) -> str:
    return f"{experience}-a{index:02d}"


def skill_id(name: str) -> str:
    return f"skill-{slugify(name)}"


def theme_id(name: str) -> str:
    return f"theme-{slugify(name)}"


def project_id(name: str) -> str:
    return f"project-{slugify(name)}"


def requirement_id(text: str, taken: Iterable[str] | None = None) -> str:
    slug = slugify(text)
    if not slug:
        raise ValueError(
            "requirement text must contain at least one alphanumeric character"
        )

    return unique_id(f"req-{slug}", taken or ())

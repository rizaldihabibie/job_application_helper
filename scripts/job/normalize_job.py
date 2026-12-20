"""Normalize a job description into data/jobs/<job-slug>.txt (stage J0)."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = Path(__file__).resolve().parents[1]
EXTRACTION_DIR = SCRIPTS_DIR / "cv" / "extraction"
for path in (PROJECT_ROOT, SCRIPTS_DIR, EXTRACTION_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import config
from ids import slugify
from normalize_cv_text import normalize_text

TITLE_LABELS = ("job title", "position", "role", "title")
COMPANY_LABELS = ("company", "organization", "employer")
_LABEL_SEPARATOR = r"\s*[:：\-–—]\s*"


def normalize_job_text(text: str) -> str:
    """Apply the doc 01 cleanup rules to a job description."""
    return normalize_text(text)


def _labeled_value(text: str, labels: tuple[str, ...]) -> str | None:
    label_pattern = "|".join(re.escape(label) for label in labels)
    pattern = re.compile(
        rf"^\s*(?:{label_pattern}){_LABEL_SEPARATOR}(.+?)\s*$",
        re.IGNORECASE,
    )

    for line in text.splitlines():
        match = pattern.match(line)
        if match is None:
            continue

        value = match.group(1).strip()
        if value:
            return value

    return None


def derive_job_slug(
    text: str,
    *,
    filename: str | Path | None = None,
    slug: str | None = None,
) -> str:
    """Derive a deterministic job slug (explicit > title > company > filename > line)."""
    if slug is not None and slug.strip():
        explicit = slugify(slug)
        if not explicit:
            raise ValueError(
                "slug must contain at least one alphanumeric character"
            )
        return explicit

    for value in (
        _labeled_value(text, TITLE_LABELS),
        _labeled_value(text, COMPANY_LABELS),
    ):
        if value:
            candidate = slugify(value)
            if candidate:
                return candidate

    if filename is not None:
        candidate = slugify(Path(filename).stem)
        if candidate:
            return candidate

    first_line = next(
        (line.strip() for line in text.splitlines() if line.strip()),
        "",
    )
    candidate = slugify(first_line)
    if not candidate:
        raise ValueError(
            "Could not derive a job slug; pass --slug explicitly"
        )

    return candidate


def write_job(path: Path, text: str, *, force: bool = False) -> bool:
    """Write the normalized JD; return True when the file changed."""
    path.parent.mkdir(parents=True, exist_ok=True)

    if path.is_file() and not force:
        if path.read_text(encoding="utf-8") == text:
            return False

        raise SystemExit(
            f"Refusing to overwrite {path}: content differs. Use --force."
        )

    path.write_text(text, encoding="utf-8")
    return True


def read_input(args: argparse.Namespace) -> str:
    if args.text is not None:
        return args.text

    if args.file is not None:
        path = Path(args.file)
        if not path.is_file():
            raise SystemExit(f"Job description not found: {path}")
        return path.read_text(encoding="utf-8")

    if not sys.stdin.isatty():
        return sys.stdin.read()

    raise SystemExit(
        "No job description provided. Use --file, --text, or pipe stdin."
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Normalize a job description (stage J0).",
    )
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--file", type=Path)
    source.add_argument("--text")
    parser.add_argument(
        "--slug",
        help="Explicit job slug; otherwise derived from title/company/filename.",
    )
    parser.add_argument(
        "--out",
        type=Path,
        help="Output path (default: data/jobs/<job-slug>.txt).",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite an existing normalized JD with different content.",
    )
    return parser


def main() -> None:
    args = build_parser().parse_args()
    raw_text = read_input(args)
    normalized = normalize_job_text(raw_text)

    if not normalized.strip():
        raise SystemExit("Job description is empty after normalization.")

    job_slug = derive_job_slug(
        normalized,
        filename=args.file,
        slug=args.slug,
    )
    output = args.out or config.job_path(job_slug)
    changed = write_job(output, normalized, force=args.force)

    print(f"Job slug: {job_slug}")
    print(f"Characters: {len(normalized)}")
    print(
        f"Output: {output}"
        + ("" if changed else " (unchanged)")
    )


if __name__ == "__main__":
    main()

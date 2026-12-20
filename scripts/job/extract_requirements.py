"""Stage J1: extract structured requirements from a normalized job description."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import config
from ids import requirement_id
from schemas.evidence import Evidence
from schemas.job import Requirement, RequirementSet, RequirementSetDraft

from llm_client import call_structured

PROMPT_PATH = config.PROMPTS_DIR / "extract_requirements.md"


def normalize_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def load_job(path: Path) -> str:
    if not path.is_file():
        raise SystemExit(f"Normalized job description not found: {path}")

    text = path.read_text(encoding="utf-8")
    if not text.strip():
        raise SystemExit(f"Job description is empty: {path}")

    return text


def jd_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def load_prompt_template() -> str:
    return PROMPT_PATH.read_text(encoding="utf-8")


def build_prompt(template: str, jd_text: str, source_file: str) -> str:
    return (
        template.replace("{{SOURCE_FILE}}", source_file)
        .replace("{{JOB_DESCRIPTION}}", jd_text)
    )


def build_requirement_set(
    draft: RequirementSetDraft,
    jd_text: str,
    source_file: str,
    *,
    jd_sha256: str | None = None,
    resolved_model: dict | None = None,
) -> RequirementSet:
    taken: set[str] = set()
    requirements: list[Requirement] = []

    for item in draft.requirements:
        identifier = requirement_id(item.text, taken)
        taken.add(identifier)

        evidence = [
            Evidence(
                source="jd",
                source_file=source_file,
                section=item_evidence.section,
                original_text=item_evidence.original_text,
            )
            for item_evidence in item.evidence
        ]

        requirements.append(
            Requirement(
                id=identifier,
                text=item.text,
                category=item.category,
                importance=item.importance,
                keywords=list(item.keywords),
                evidence=evidence,
            )
        )

    return RequirementSet(
        job_title=draft.job_title,
        company=draft.company,
        source_file=source_file,
        requirements=requirements,
        jd_sha256=jd_sha256,
        resolved_model=resolved_model,
    )


def validate_requirement_evidence(
    requirement_set: RequirementSet,
    jd_text: str,
) -> list[str]:
    errors: list[str] = []
    normalized_jd = normalize_whitespace(jd_text)

    for requirement in requirement_set.requirements:
        if not requirement.evidence:
            errors.append(f"requirement {requirement.id}: no evidence")
            continue

        for index, evidence in enumerate(requirement.evidence, start=1):
            if evidence.source != "jd":
                errors.append(
                    f"requirement {requirement.id} evidence #{index}: "
                    f"invalid source {evidence.source!r}"
                )

            if evidence.source_file != requirement_set.source_file:
                errors.append(
                    f"requirement {requirement.id} evidence #{index}: "
                    f"source_file {evidence.source_file!r} does not match "
                    f"{requirement_set.source_file!r}"
                )

            if not evidence.original_text.strip():
                errors.append(
                    f"requirement {requirement.id} evidence #{index}: "
                    "empty original_text"
                )
                continue

            if normalize_whitespace(evidence.original_text) not in normalized_jd:
                preview = normalize_whitespace(evidence.original_text)[:80]
                errors.append(
                    f"requirement {requirement.id} evidence #{index}: "
                    f"not found in the job description: {preview!r}"
                )

    return errors


def load_cached(
    path: Path,
    expected_hash: str,
    source_file: str,
) -> RequirementSet | None:
    if not path.is_file():
        return None

    try:
        cached = RequirementSet.model_validate_json(
            path.read_text(encoding="utf-8")
        )
    except Exception:
        return None

    if cached.jd_sha256 != expected_hash:
        return None

    if cached.source_file != source_file:
        return None

    return cached


def write_requirement_set(
    path: Path,
    requirement_set: RequirementSet,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            requirement_set.model_dump(mode="json"),
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )


def extract_requirement_set(
    jd_text: str,
    source_file: str,
    profile: config.ModelProfile,
    *,
    client=None,
) -> RequirementSet:
    template = load_prompt_template()
    prompt = build_prompt(template, jd_text, source_file)
    draft = call_structured(
        prompt,
        RequirementSetDraft,
        profile,
        client=client,
    )

    return build_requirement_set(
        draft,
        jd_text,
        source_file,
        jd_sha256=jd_hash(jd_text),
        resolved_model=profile.as_dict(),
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Extract structured requirements from a job description (J1).",
    )
    parser.add_argument(
        "--job",
        type=Path,
        required=True,
        help="Normalized job description (data/jobs/<job-slug>.txt).",
    )
    parser.add_argument(
        "--candidate",
        required=True,
        help="Candidate slug used in the output filename.",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=None,
        help=(
            "Output path (default: "
            "data/processed/<candidate>_<job>_requirements.json)."
        ),
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Ignore a cached requirements file and regenerate.",
    )
    return parser


def main() -> None:
    args = build_parser().parse_args()
    jd_text = load_job(args.job)
    source_file = args.job.name
    output = args.out or config.requirements_path(
        args.candidate,
        args.job.stem,
    )
    digest = jd_hash(jd_text)

    if not args.force:
        cached = load_cached(output, digest, source_file)
        if cached is not None:
            print(f"Reusing cached requirements: {output}")
            print(f"Requirements: {len(cached.requirements)}")
            return

    profile = config.require_ollama(
        config.resolve_stage("requirement_extraction")
    )
    requirement_set = extract_requirement_set(
        jd_text,
        source_file,
        profile,
    )

    errors = validate_requirement_evidence(requirement_set, jd_text)
    if errors:
        print(
            f"Requirement extraction FAILED ({len(errors)} errors):",
            file=sys.stderr,
        )
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        raise SystemExit(1)

    write_requirement_set(output, requirement_set)

    print(f"Model: {profile.model} ({profile.provider})")
    print(f"Requirements: {len(requirement_set.requirements)}")
    print(f"Output: {output}")


if __name__ == "__main__":
    main()

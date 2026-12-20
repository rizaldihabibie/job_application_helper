"""Stage J2: map job requirements to KB nodes and resolve evidence."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import config
from kb_index import build_node_index, project_index
from resolve_matches import resolve_assessments
from schemas.career import CareerKnowledgeBase
from schemas.job import RequirementSet
from schemas.match import (
    AssessmentBatchDraft,
    AssessmentSet,
    RequirementAssessment,
)

from llm_client import call_structured

PROMPT_PATH = config.PROMPTS_DIR / "match_requirements.md"


def load_requirements(path: Path) -> RequirementSet:
    if not path.is_file():
        raise SystemExit(f"Requirements file not found: {path}")

    return RequirementSet.model_validate_json(
        path.read_text(encoding="utf-8")
    )


def load_kb(path: Path) -> CareerKnowledgeBase:
    if not path.is_file():
        raise SystemExit(f"Knowledge base not found: {path}")

    return CareerKnowledgeBase.model_validate_json(
        path.read_text(encoding="utf-8")
    )


def _canonical_hash(model) -> str:
    payload = json.dumps(
        model.model_dump(mode="json"),
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def requirements_hash(requirement_set: RequirementSet) -> str:
    return _canonical_hash(requirement_set)


def kb_hash(kb: CareerKnowledgeBase) -> str:
    return _canonical_hash(kb)


def batch_items(items: list, size: int) -> list[list]:
    if size < 1:
        raise ValueError(f"Batch size must be at least 1, got {size}")

    return [items[index : index + size] for index in range(0, len(items), size)]


def load_prompt_template() -> str:
    return PROMPT_PATH.read_text(encoding="utf-8")


def build_prompt(
    template: str,
    requirements: list,
    projection: dict,
) -> str:
    requirement_payload = [
        requirement.model_dump(mode="json") for requirement in requirements
    ]

    return template.replace(
        "{{REQUIREMENTS}}",
        json.dumps(requirement_payload, indent=2, ensure_ascii=False),
    ).replace(
        "{{KB_PROJECTION}}",
        json.dumps(projection, indent=2, ensure_ascii=False),
    )


def match_assessments(
    requirement_set: RequirementSet,
    kb: CareerKnowledgeBase,
    profile: config.ModelProfile,
    *,
    client=None,
    batch_size: int | None = None,
) -> list[RequirementAssessment]:
    index = build_node_index(kb)
    projection = project_index(index)
    template = load_prompt_template()
    size = config.resolve_batch_size(batch_size)

    collected: list[RequirementAssessment] = []

    for batch in batch_items(requirement_set.requirements, size):
        prompt = build_prompt(template, batch, projection)
        draft = call_structured(
            prompt,
            AssessmentBatchDraft,
            profile,
            client=client,
        )
        collected.extend(draft.assessments)

    return resolve_assessments(collected, requirement_set, index)


def build_assessment_set(
    *,
    candidate: str,
    job: str,
    requirements_file: str,
    kb_file: str,
    requirement_set: RequirementSet,
    kb: CareerKnowledgeBase,
    profile: config.ModelProfile,
    client=None,
    batch_size: int | None = None,
) -> AssessmentSet:
    assessments = match_assessments(
        requirement_set,
        kb,
        profile,
        client=client,
        batch_size=batch_size,
    )

    return AssessmentSet(
        candidate=candidate,
        job=job,
        requirements_file=requirements_file,
        kb_file=kb_file,
        requirements_sha256=requirements_hash(requirement_set),
        kb_sha256=kb_hash(kb),
        resolved_model=profile.as_dict(),
        assessments=assessments,
    )


def load_cached(
    path: Path,
    expected_requirements_hash: str,
    expected_kb_hash: str,
) -> AssessmentSet | None:
    if not path.is_file():
        return None

    try:
        cached = AssessmentSet.model_validate_json(
            path.read_text(encoding="utf-8")
        )
    except Exception:
        return None

    if cached.requirements_sha256 != expected_requirements_hash:
        return None

    if cached.kb_sha256 != expected_kb_hash:
        return None

    return cached


def write_assessment_set(
    path: Path,
    assessment_set: AssessmentSet,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            assessment_set.model_dump(mode="json"),
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Map requirements to KB nodes (J2).",
    )
    parser.add_argument(
        "--requirements",
        type=Path,
        required=True,
        help="Requirement set produced by J1.",
    )
    parser.add_argument(
        "--kb",
        type=Path,
        default=config.KB_PATH,
        help="Career knowledge base (default: data/career/career_knowledge_base.json).",
    )
    parser.add_argument(
        "--candidate",
        required=True,
        help="Candidate slug used in the output filename.",
    )
    parser.add_argument(
        "--job",
        required=True,
        help="Job slug used in the output filename.",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=None,
        help=(
            "Output path (default: "
            "data/processed/<candidate>_<job>_assessments.json)."
        ),
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Ignore a cached assessments file and regenerate.",
    )
    return parser


def main() -> None:
    args = build_parser().parse_args()
    requirement_set = load_requirements(args.requirements)
    kb = load_kb(args.kb)
    output = args.out or config.assessments_path(args.candidate, args.job)

    expected_requirements_hash = requirements_hash(requirement_set)
    expected_kb_hash = kb_hash(kb)

    if not args.force:
        cached = load_cached(
            output,
            expected_requirements_hash,
            expected_kb_hash,
        )
        if cached is not None:
            print(f"Reusing cached assessments: {output}")
            print(f"Assessments: {len(cached.assessments)}")
            return

    profile = config.require_ollama(
        config.resolve_stage("requirement_matching")
    )
    assessment_set = build_assessment_set(
        candidate=args.candidate,
        job=args.job,
        requirements_file=str(args.requirements),
        kb_file=str(args.kb),
        requirement_set=requirement_set,
        kb=kb,
        profile=profile,
    )
    write_assessment_set(output, assessment_set)

    print(f"Model: {profile.model} ({profile.provider})")
    print(f"Assessments: {len(assessment_set.assessments)}")
    print(f"Output: {output}")


if __name__ == "__main__":
    main()

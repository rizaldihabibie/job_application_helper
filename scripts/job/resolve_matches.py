"""Resolve J2 citations against the KB index and validate assessments (T5)."""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = Path(__file__).resolve().parents[1]
for path in (PROJECT_ROOT, SCRIPTS_DIR, Path(__file__).resolve().parent):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from schemas.job import RequirementSet
from schemas.match import (
    MatchStatus,
    MatchedNode,
    RequirementAssessment,
)

from kb_index import KnowledgeIndex, NodeEntry


class ResolutionError(ValueError):
    """Raised when a citation or assessment breaks a matching invariant."""


def normalize_whitespace(text: str) -> str:
    return " ".join(text.split())


def validate_supporting_text(
    entry: NodeEntry,
    supporting_text: str,
) -> None:
    normalized = normalize_whitespace(supporting_text)

    if not normalized:
        raise ResolutionError(
            f"{entry.node_type.value} {entry.node_id!r} has no supporting text"
        )

    if not any(
        normalized in normalize_whitespace(text) for text in entry.evidence
    ):
        raise ResolutionError(
            f"supporting text for {entry.node_type.value} "
            f"{entry.node_id!r} is not a substring of the KB evidence"
        )


def resolve_node(
    index: KnowledgeIndex,
    matched: MatchedNode,
) -> MatchedNode:
    entry = index.get(matched.node_type, matched.node_id)

    if entry is None:
        other_types = index.types_for(matched.node_id)
        if other_types:
            found = ", ".join(sorted(item.value for item in other_types))
            raise ResolutionError(
                f"{matched.node_id!r} is a {found} node, not "
                f"{matched.node_type.value!r}"
            )

        raise ResolutionError(
            f"unknown {matched.node_type.value} id {matched.node_id!r}"
        )

    if not entry.evidence:
        raise ResolutionError(
            f"{entry.node_type.value} {entry.node_id!r} has no KB evidence"
        )

    supporting_text = entry.evidence[0]
    validate_supporting_text(entry, supporting_text)

    return MatchedNode(
        node_type=entry.node_type,
        node_id=entry.node_id,
        supporting_text=supporting_text,
    )


def resolve_assessments(
    assessments: list[RequirementAssessment],
    requirements: RequirementSet,
    index: KnowledgeIndex,
) -> list[RequirementAssessment]:
    errors: list[str] = []
    expected = [requirement.id for requirement in requirements.requirements]
    expected_set = set(expected)
    by_requirement: dict[str, RequirementAssessment] = {}

    for assessment in assessments:
        if assessment.requirement_id in by_requirement:
            errors.append(
                f"duplicate assessment for {assessment.requirement_id!r}"
            )
            continue

        if assessment.requirement_id not in expected_set:
            errors.append(
                f"unknown requirement id {assessment.requirement_id!r}"
            )
            continue

        by_requirement[assessment.requirement_id] = assessment

    for requirement_id in expected:
        if requirement_id not in by_requirement:
            errors.append(f"missing assessment for {requirement_id!r}")

    resolved: list[RequirementAssessment] = []

    for requirement_id in expected:
        assessment = by_requirement.get(requirement_id)
        if assessment is None:
            continue

        if (
            assessment.status
            in (MatchStatus.MET, MatchStatus.PARTIALLY_MET)
            and not assessment.matched_nodes
        ):
            errors.append(
                f"{requirement_id!r} is {assessment.status.value} but cites "
                "no nodes"
            )
            continue

        matched_nodes: list[MatchedNode] = []
        for matched in assessment.matched_nodes:
            try:
                matched_nodes.append(resolve_node(index, matched))
            except ResolutionError as error:
                errors.append(f"{requirement_id!r}: {error}")

        resolved.append(
            assessment.model_copy(update={"matched_nodes": matched_nodes})
        )

    if errors:
        raise ResolutionError("\n".join(errors))

    return resolved

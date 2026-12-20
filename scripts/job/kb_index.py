"""Deterministic KB node index, derived IDs, and compact J2 projection.

The KB does not assign IDs to technologies, education, or certifications, so J2
derives stable IDs for them:

- ``technology-<slug>`` from the technology name.
- ``education-<n>`` from the 1-based position in ``kb.education``.
- ``certification-<n>`` from the 1-based position in ``kb.certifications``.

Every other citable entity already has a KB-assigned ID.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = Path(__file__).resolve().parents[1]
EXTRACTION_DIR = SCRIPTS_DIR / "cv" / "extraction"
for path in (PROJECT_ROOT, SCRIPTS_DIR, EXTRACTION_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from ids import slugify
from schemas.career import CareerKnowledgeBase, Certification, Education
from schemas.evidence import Evidence
from schemas.match import NodeType

EVIDENCE_PREVIEW_CHARS = 200


def _collapse(text: str) -> str:
    return " ".join(text.split())


def _preview(text: str) -> str:
    collapsed = _collapse(text)
    if len(collapsed) <= EVIDENCE_PREVIEW_CHARS:
        return collapsed
    return collapsed[: EVIDENCE_PREVIEW_CHARS - 3].rstrip() + "..."


def _evidence_texts(evidence: list[Evidence]) -> tuple[str, ...]:
    return tuple(
        item.original_text for item in evidence if item.original_text.strip()
    )


def technology_id(name: str) -> str:
    slug = slugify(name)
    if not slug:
        raise ValueError(f"technology name has no slug: {name!r}")
    return f"technology-{slug}"


def education_id(index: int) -> str:
    return f"education-{index}"


def certification_id(index: int) -> str:
    return f"certification-{index}"


@dataclass(frozen=True)
class NodeEntry:
    node_type: NodeType
    node_id: str
    description: str
    technologies: tuple[str, ...] = ()
    evidence: tuple[str, ...] = ()

    def projection(self) -> dict:
        return {
            "id": self.node_id,
            "description": self.description,
            "technologies": list(self.technologies),
            "evidence": _preview(self.evidence[0]) if self.evidence else "",
        }


@dataclass(frozen=True)
class KnowledgeIndex:
    entries: dict[NodeType, dict[str, NodeEntry]]
    types_by_id: dict[str, frozenset[NodeType]]

    def get(self, node_type: NodeType, node_id: str) -> NodeEntry | None:
        return self.entries.get(node_type, {}).get(node_id)

    def types_for(self, node_id: str) -> frozenset[NodeType]:
        return self.types_by_id.get(node_id, frozenset())

    def ordered_entries(self) -> list[NodeEntry]:
        return [
            entry
            for node_type in NodeType
            for entry in sorted(
                self.entries.get(node_type, {}).values(),
                key=lambda item: item.node_id,
            )
        ]


class _IndexBuilder:
    def __init__(self) -> None:
        self._entries: dict[NodeType, dict[str, NodeEntry]] = {
            node_type: {} for node_type in NodeType
        }

    def add(self, entry: NodeEntry) -> None:
        bucket = self._entries[entry.node_type]
        if entry.node_id in bucket:
            raise ValueError(
                f"duplicate {entry.node_type.value} id {entry.node_id!r}"
            )
        bucket[entry.node_id] = entry

    def build(self) -> KnowledgeIndex:
        types_by_id: dict[str, set[NodeType]] = {}
        for node_type, bucket in self._entries.items():
            for node_id in bucket:
                types_by_id.setdefault(node_id, set()).add(node_type)

        return KnowledgeIndex(
            entries={
                node_type: dict(bucket)
                for node_type, bucket in self._entries.items()
            },
            types_by_id={
                node_id: frozenset(node_types)
                for node_id, node_types in types_by_id.items()
            },
        )


def _education_description(education: Education) -> str:
    parts = [
        part.strip(" |")
        for part in (education.degree, education.institution)
        if part and part.strip(" |")
    ]
    return " at ".join(parts) if parts else "Education"


def _certification_description(certification: Certification) -> str:
    if certification.issuer:
        return f"{certification.name} ({certification.issuer})"
    return certification.name


def _collect_technologies(
    kb: CareerKnowledgeBase,
) -> dict[str, tuple[str, tuple[str, ...]]]:
    collected: dict[str, tuple[str, tuple[str, ...]]] = {}

    def offer(name: str, evidence: list[Evidence]) -> None:
        node_id = technology_id(name)
        texts = _evidence_texts(evidence)

        if node_id not in collected:
            collected[node_id] = (name, texts)
        elif not collected[node_id][1] and texts:
            collected[node_id] = (name, texts)

    for experience in kb.experiences:
        for responsibility in experience.responsibilities:
            for technology in responsibility.technologies:
                offer(technology, responsibility.evidence)

        for technology in experience.technologies:
            offer(technology, experience.evidence)

    for project in kb.projects:
        for technology in project.technologies:
            offer(technology, project.evidence)

    return collected


def build_node_index(kb: CareerKnowledgeBase) -> KnowledgeIndex:
    builder = _IndexBuilder()

    for experience in kb.experiences:
        end = experience.end_date or "Present"
        builder.add(
            NodeEntry(
                node_type=NodeType.EXPERIENCE,
                node_id=experience.id,
                description=(
                    f"{experience.title} at {experience.company} "
                    f"({experience.start_date}\u2013{end})"
                ),
                technologies=tuple(experience.technologies),
                evidence=_evidence_texts(experience.evidence),
            )
        )

        for responsibility in experience.responsibilities:
            builder.add(
                NodeEntry(
                    node_type=NodeType.RESPONSIBILITY,
                    node_id=responsibility.id,
                    description=responsibility.description,
                    technologies=tuple(responsibility.technologies),
                    evidence=_evidence_texts(responsibility.evidence),
                )
            )

    for skill in kb.skills:
        builder.add(
            NodeEntry(
                node_type=NodeType.SKILL,
                node_id=skill.id,
                description=skill.name,
                evidence=_evidence_texts(skill.evidence),
            )
        )

    for achievement in kb.achievements:
        builder.add(
            NodeEntry(
                node_type=NodeType.ACHIEVEMENT,
                node_id=achievement.id,
                description=achievement.description,
                evidence=_evidence_texts(achievement.evidence),
            )
        )

    for theme in kb.themes:
        builder.add(
            NodeEntry(
                node_type=NodeType.THEME,
                node_id=theme.id,
                description=theme.description or theme.name,
                evidence=_evidence_texts(theme.evidence),
            )
        )

    for technology, (name, evidence) in _collect_technologies(kb).items():
        builder.add(
            NodeEntry(
                node_type=NodeType.TECHNOLOGY,
                node_id=technology,
                description=name,
                technologies=(name,),
                evidence=evidence,
            )
        )

    for position, education in enumerate(kb.education, start=1):
        builder.add(
            NodeEntry(
                node_type=NodeType.EDUCATION,
                node_id=education_id(position),
                description=_education_description(education),
                evidence=_evidence_texts(education.evidence),
            )
        )

    for position, certification in enumerate(kb.certifications, start=1):
        builder.add(
            NodeEntry(
                node_type=NodeType.CERTIFICATION,
                node_id=certification_id(position),
                description=_certification_description(certification),
                evidence=_evidence_texts(certification.evidence),
            )
        )

    return builder.build()


def project_index(index: KnowledgeIndex) -> dict[str, list[dict]]:
    return {
        node_type.value: [
            entry.projection()
            for entry in sorted(
                index.entries.get(node_type, {}).values(),
                key=lambda item: item.node_id,
            )
        ]
        for node_type in NodeType
    }

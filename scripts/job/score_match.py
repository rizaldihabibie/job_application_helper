"""Stage J3: deterministic scoring of requirement assessments."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = Path(__file__).resolve().parents[1]
for path in (PROJECT_ROOT, SCRIPTS_DIR, Path(__file__).resolve().parent):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import config
from schemas.job import Importance, RequirementSet
from schemas.match import (
    AssessmentSet,
    MatchStatus,
    RequirementAssessment,
    ScoreBreakdown,
)


def coverage_for(
    status: MatchStatus,
    scoring: config.ScoringConfig,
) -> float | None:
    return scoring.coverage_factors.get(status.value)


def weight_for(
    importance: Importance,
    scoring: config.ScoringConfig,
) -> float:
    return scoring.importance_weights[importance.value]


def band_for(
    overall: float | None,
    cutoffs: dict[str, float],
) -> str | None:
    if overall is None:
        return None

    if overall >= cutoffs["strong"]:
        return "strong"

    if overall >= cutoffs["moderate"]:
        return "moderate"

    return "weak"


def _subscores(
    contributions: list[dict],
    key: str,
) -> dict[str, float]:
    groups: dict[str, dict[str, float]] = {}

    for contribution in contributions:
        if contribution["coverage"] is None:
            continue

        group = groups.setdefault(
            contribution[key],
            {"weighted": 0.0, "weight": 0.0},
        )
        group["weighted"] += contribution["contribution"]
        group["weight"] += contribution["weight"]

    return {
        name: round(100 * values["weighted"] / values["weight"], 2)
        for name, values in sorted(groups.items())
        if values["weight"]
    }


def score_assessments(
    requirements: RequirementSet,
    assessments: list[RequirementAssessment],
    scoring: config.ScoringConfig | None = None,
) -> ScoreBreakdown:
    scoring = scoring or config.resolve_scoring_config()

    by_requirement: dict[str, RequirementAssessment] = {}
    for assessment in assessments:
        if assessment.requirement_id in by_requirement:
            raise ValueError(
                f"Duplicate assessment for {assessment.requirement_id!r}"
            )
        by_requirement[assessment.requirement_id] = assessment

    expected = [requirement.id for requirement in requirements.requirements]
    missing = [
        requirement_id
        for requirement_id in expected
        if requirement_id not in by_requirement
    ]
    extra = sorted(set(by_requirement) - set(expected))

    if missing or extra:
        raise ValueError(
            f"Assessment mismatch; missing={missing}, extra={extra}"
        )

    contributions: list[dict] = []

    for requirement in requirements.requirements:
        assessment = by_requirement[requirement.id]
        weight = weight_for(requirement.importance, scoring)
        coverage = coverage_for(assessment.status, scoring)

        contributions.append(
            {
                "requirement_id": requirement.id,
                "category": requirement.category.value,
                "importance": requirement.importance.value,
                "status": assessment.status.value,
                "weight": weight,
                "coverage": coverage,
                "contribution": (
                    None if coverage is None else weight * coverage
                ),
            }
        )

    scorable = [
        contribution
        for contribution in contributions
        if contribution["coverage"] is not None
    ]
    total_weight = sum(
        contribution["weight"] for contribution in scorable
    )

    if scorable and total_weight:
        raw_overall = round(
            100
            * sum(
                contribution["contribution"]
                for contribution in scorable
            )
            / total_weight,
            2,
        )
    else:
        raw_overall = None

    must_haves = [
        contribution
        for contribution in contributions
        if contribution["importance"] == Importance.MUST_HAVE.value
    ]

    if must_haves:
        met = sum(
            1
            for contribution in must_haves
            if contribution["status"] == MatchStatus.MET.value
        )
        partially_met = sum(
            1
            for contribution in must_haves
            if contribution["status"] == MatchStatus.PARTIALLY_MET.value
        )
        must_have_coverage_raw = (
            met + 0.5 * partially_met
        ) / len(must_haves)
        must_have_coverage = round(must_have_coverage_raw, 4)
    else:
        must_have_coverage_raw = None
        must_have_coverage = None

    overall = raw_overall
    gated = False

    if (
        raw_overall is not None
        and must_have_coverage_raw is not None
        and must_have_coverage_raw < scoring.must_have_threshold
    ):
        overall = round(min(raw_overall, scoring.must_have_cap), 2)
        gated = True

    return ScoreBreakdown(
        overall=overall,
        raw_overall=raw_overall,
        band=band_for(overall, dict(scoring.band_cutoffs)),
        gated=gated,
        gate_threshold=scoring.must_have_threshold,
        gate_cap=scoring.must_have_cap,
        by_category=_subscores(contributions, "category"),
        by_importance=_subscores(contributions, "importance"),
        must_have_coverage=must_have_coverage,
        contributions=contributions,
    )


def load_requirements(path: Path) -> RequirementSet:
    if not path.is_file():
        raise SystemExit(f"Requirements file not found: {path}")

    return RequirementSet.model_validate_json(
        path.read_text(encoding="utf-8")
    )


def load_assessments(path: Path) -> AssessmentSet:
    if not path.is_file():
        raise SystemExit(f"Assessments file not found: {path}")

    return AssessmentSet.model_validate_json(
        path.read_text(encoding="utf-8")
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Score requirement assessments (J3).",
    )
    parser.add_argument(
        "--requirements",
        type=Path,
        required=True,
        help="Requirement set produced by J1.",
    )
    parser.add_argument(
        "--assessments",
        type=Path,
        required=True,
        help="Assessment set produced by J2.",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=None,
        help="Write the score breakdown JSON here (default: stdout).",
    )
    return parser


def main() -> None:
    args = build_parser().parse_args()
    requirements = load_requirements(args.requirements)
    assessment_set = load_assessments(args.assessments)
    breakdown = score_assessments(
        requirements,
        assessment_set.assessments,
    )
    payload = json.dumps(
        breakdown.model_dump(mode="json"),
        indent=2,
        ensure_ascii=False,
    )

    if args.out is None:
        print(payload)
        return

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(payload + "\n", encoding="utf-8")
    print(f"Output: {args.out}")


if __name__ == "__main__":
    main()

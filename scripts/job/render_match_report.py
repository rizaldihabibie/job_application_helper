"""Stage J4: assemble the match report and render deterministic Markdown."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = Path(__file__).resolve().parents[1]
for path in (PROJECT_ROOT, SCRIPTS_DIR, Path(__file__).resolve().parent):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import config
from schemas.job import Requirement, RequirementSet
from schemas.match import (
    AssessmentSet,
    MatchReport,
    MatchStatus,
    RequirementAssessment,
    ScoreBreakdown,
)

DEFAULT_PATH_USED = "extract=ai,match=ai"


def _now() -> str:
    return (
        datetime.now(timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )


def _weight(requirement: Requirement, scoring: config.ScoringConfig) -> float:
    return scoring.importance_weights[requirement.importance.value]


def _supporting_texts(assessment: RequirementAssessment) -> list[str]:
    texts: list[str] = []

    for node in assessment.matched_nodes:
        text = node.supporting_text.strip()
        if text and text not in texts:
            texts.append(text)

    return texts


def _ordered_by_weight(
    requirement_ids: list[str],
    requirement_by_id: dict[str, Requirement],
    scoring: config.ScoringConfig,
) -> list[str]:
    return sorted(
        requirement_ids,
        key=lambda requirement_id: (
            -_weight(requirement_by_id[requirement_id], scoring),
            requirement_id,
        ),
    )


def build_strengths(
    requirement_set: RequirementSet,
    assessments: list[RequirementAssessment],
    scoring: config.ScoringConfig,
) -> list[str]:
    requirement_by_id = {
        requirement.id: requirement
        for requirement in requirement_set.requirements
    }
    met = [
        assessment.requirement_id
        for assessment in assessments
        if assessment.status is MatchStatus.MET
    ]

    strengths: list[str] = []

    for requirement_id in _ordered_by_weight(
        met,
        requirement_by_id,
        scoring,
    ):
        assessment = next(
            item
            for item in assessments
            if item.requirement_id == requirement_id
        )
        evidence = _supporting_texts(assessment)
        suffix = f" \u2014 {' | '.join(evidence)}" if evidence else ""
        strengths.append(f"{requirement_by_id[requirement_id].text}{suffix}")

    return strengths


def build_gaps(
    requirement_set: RequirementSet,
    assessments: list[RequirementAssessment],
    scoring: config.ScoringConfig,
) -> list[str]:
    requirement_by_id = {
        requirement.id: requirement
        for requirement in requirement_set.requirements
    }
    assessment_by_id = {
        assessment.requirement_id: assessment for assessment in assessments
    }
    gap_ids = [
        assessment.requirement_id
        for assessment in assessments
        if assessment.status
        in (MatchStatus.NOT_MET, MatchStatus.PARTIALLY_MET)
    ]

    gaps: list[str] = []

    for requirement_id in _ordered_by_weight(
        gap_ids,
        requirement_by_id,
        scoring,
    ):
        assessment = assessment_by_id[requirement_id]
        missing = "; ".join(assessment.gaps) or (
            "no supporting evidence in the KB"
        )
        label = (
            "Partially met"
            if assessment.status is MatchStatus.PARTIALLY_MET
            else "Not met"
        )
        gaps.append(
            f"{label}: {requirement_by_id[requirement_id].text} "
            f"\u2014 {missing}"
        )

    return gaps


def build_match_report(
    *,
    candidate: str,
    job: str,
    kb_file: str,
    jd_file: str,
    requirement_set: RequirementSet,
    assessment_set: AssessmentSet,
    score: ScoreBreakdown,
    generated_at: str,
    path_used: str = DEFAULT_PATH_USED,
    scoring: config.ScoringConfig | None = None,
) -> MatchReport:
    scoring = scoring or config.resolve_scoring_config()
    assessment_by_id = {
        assessment.requirement_id: assessment
        for assessment in assessment_set.assessments
    }
    missing = [
        requirement.id
        for requirement in requirement_set.requirements
        if requirement.id not in assessment_by_id
    ]
    extra = sorted(
        set(assessment_by_id)
        - {requirement.id for requirement in requirement_set.requirements}
    )

    if missing:
        raise ValueError(f"Missing assessments for: {missing}")
    if extra:
        raise ValueError(f"Extra assessments for: {extra}")

    ordered_assessments = [
        assessment_by_id[requirement.id]
        for requirement in requirement_set.requirements
    ]

    return MatchReport(
        candidate=candidate,
        job=job,
        kb_file=kb_file,
        jd_file=jd_file,
        resolved_model_config={
            "requirement_extraction": requirement_set.resolved_model or {},
            "requirement_matching": assessment_set.resolved_model,
        },
        score=score,
        assessments=ordered_assessments,
        strengths=build_strengths(
            requirement_set,
            ordered_assessments,
            scoring,
        ),
        gaps=build_gaps(
            requirement_set,
            ordered_assessments,
            scoring,
        ),
        generated_at=generated_at,
        path_used=path_used,
    )


def _fmt(value) -> str:
    if value is None:
        return "n/a"
    return str(value)


def _model_label(model_config: dict | None) -> str:
    if not model_config:
        return "n/a"
    model = model_config.get("model")
    provider = model_config.get("provider")
    if model and provider:
        return f"{model} ({provider})"
    return str(model or provider or "n/a")


def _gate_line(score: ScoreBreakdown) -> str:
    if not score.gated:
        return (
            f"- **Must-have gate:** not triggered "
            f"(threshold {_fmt(score.gate_threshold)}, "
            f"cap {_fmt(score.gate_cap)})"
        )

    return (
        f"- **Must-have gate:** applied \u2014 coverage "
        f"{_fmt(score.must_have_coverage)} < "
        f"{_fmt(score.gate_threshold)}; overall capped at "
        f"{_fmt(score.overall)} (raw {_fmt(score.raw_overall)}, cap "
        f"{_fmt(score.gate_cap)})"
    )


def _subscore_table(title: str, values: dict[str, float]) -> list[str]:
    lines = [f"### {title}", "", "| Group | Score |", "| --- | ---: |"]

    if not values:
        lines.append("| n/a | n/a |")
    else:
        for name, value in values.items():
            lines.append(f"| {name} | {_fmt(value)} |")

    return lines


def _assessment_section(
    assessment: RequirementAssessment,
    importance: str | None,
) -> list[str]:
    lines = [
        f"### {assessment.requirement_id} \u2014 {assessment.status.value}",
        "",
        f"- **Importance:** {importance or 'n/a'}",
        f"- **Confidence:** {assessment.confidence.value}",
        f"- **Reasoning:** {assessment.reasoning}",
    ]

    if assessment.matched_nodes:
        lines.append("- **Matched nodes:**")
        for node in assessment.matched_nodes:
            lines.append(
                f"  - `{node.node_id}` ({node.node_type.value}): "
                f"\"{node.supporting_text}\""
            )
    else:
        lines.append("- **Matched nodes:** none")

    gaps = "; ".join(assessment.gaps) if assessment.gaps else "none"
    lines.append(f"- **Gaps:** {gaps}")

    return lines


def render_markdown(report: MatchReport) -> str:
    score = report.score
    lines = [
        f"# Match Report \u2014 {report.candidate} \u2192 {report.job}",
        "",
        f"- **KB:** {report.kb_file}",
        f"- **JD:** {report.jd_file}",
        f"- **Generated:** {report.generated_at}",
        f"- **Path:** {report.path_used}",
        "- **Model (extraction):** "
        f"{_model_label(report.resolved_model_config.get('requirement_extraction'))}",
        "- **Model (matching):** "
        f"{_model_label(report.resolved_model_config.get('requirement_matching'))}",
        "",
        "## Score",
        "",
        f"- **Overall:** {_fmt(score.overall)} / 100 "
        f"({_fmt(score.band)})",
        f"- **Raw overall:** {_fmt(score.raw_overall)}",
        f"- **Must-have coverage:** {_fmt(score.must_have_coverage)}",
        _gate_line(score),
        f"- **Gated:** {'yes' if score.gated else 'no'}",
        "",
    ]

    lines.extend(_subscore_table("By category", score.by_category))
    lines.append("")
    lines.extend(_subscore_table("By importance", score.by_importance))
    lines.append("")

    lines.extend(["## Strengths", ""])
    lines.extend(
        [f"- {item}" for item in report.strengths] or ["- none"]
    )
    lines.append("")

    lines.extend(["## Gaps", ""])
    lines.extend([f"- {item}" for item in report.gaps] or ["- none"])
    lines.append("")

    unknown = [
        assessment
        for assessment in report.assessments
        if assessment.status is MatchStatus.UNKNOWN
    ]
    lines.extend(["## Unknown", ""])
    lines.extend(
        [f"- {assessment.requirement_id}" for assessment in unknown]
        or ["- none"]
    )
    lines.append("")

    lines.extend(["## Requirements", ""])
    importance_by_id = {
        contribution["requirement_id"]: contribution.get("importance")
        for contribution in score.contributions
    }
    for assessment in report.assessments:
        lines.extend(
            _assessment_section(
                assessment,
                importance_by_id.get(assessment.requirement_id),
            )
        )
        lines.append("")

    lines.extend(
        [
            "## Contributions",
            "",
            "| Requirement | Weight | Coverage | Contribution |",
            "| --- | ---: | ---: | ---: |",
        ]
    )
    for contribution in score.contributions:
        lines.append(
            f"| {contribution['requirement_id']} "
            f"| {_fmt(contribution['weight'])} "
            f"| {_fmt(contribution['coverage'])} "
            f"| {_fmt(contribution['contribution'])} |"
        )

    return "\n".join(lines).rstrip() + "\n"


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


def load_score(path: Path) -> ScoreBreakdown:
    if not path.is_file():
        raise SystemExit(f"Score file not found: {path}")
    return ScoreBreakdown.model_validate_json(
        path.read_text(encoding="utf-8")
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Assemble the match report (J4).",
    )
    parser.add_argument("--requirements", type=Path, required=True)
    parser.add_argument("--assessments", type=Path, required=True)
    parser.add_argument("--score", type=Path, required=True)
    parser.add_argument("--kb", type=Path, default=config.KB_PATH)
    parser.add_argument("--candidate", required=True)
    parser.add_argument("--job", required=True)
    parser.add_argument(
        "--jd",
        type=Path,
        default=None,
        help="Normalized JD path (default: data/jobs/<job>.txt).",
    )
    parser.add_argument(
        "--generated-at",
        default=None,
        help="ISO timestamp (default: current UTC time).",
    )
    parser.add_argument(
        "--path-used",
        default=DEFAULT_PATH_USED,
        help=f"Path description recorded in the report (default: {DEFAULT_PATH_USED}).",
    )
    parser.add_argument(
        "--out-json",
        type=Path,
        default=None,
        help="Default: data/reports/<candidate>_<job>_match_report.json.",
    )
    parser.add_argument(
        "--out-md",
        type=Path,
        default=None,
        help="Default: data/reports/<candidate>_<job>_match_report.md.",
    )
    return parser


def main() -> None:
    args = build_parser().parse_args()
    requirement_set = load_requirements(args.requirements)
    assessment_set = load_assessments(args.assessments)
    score = load_score(args.score)

    jd_file = args.jd or config.job_path(args.job)
    report = build_match_report(
        candidate=args.candidate,
        job=args.job,
        kb_file=str(args.kb),
        jd_file=str(jd_file),
        requirement_set=requirement_set,
        assessment_set=assessment_set,
        score=score,
        generated_at=args.generated_at or _now(),
        path_used=args.path_used,
    )

    out_json = args.out_json or config.match_report_json_path(
        args.candidate,
        args.job,
    )
    out_md = args.out_md or config.match_report_md_path(
        args.candidate,
        args.job,
    )

    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(
        json.dumps(
            report.model_dump(mode="json"),
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )

    out_md.parent.mkdir(parents=True, exist_ok=True)
    out_md.write_text(render_markdown(report), encoding="utf-8")

    print(f"JSON: {out_json}")
    print(f"Markdown: {out_md}")


if __name__ == "__main__":
    main()

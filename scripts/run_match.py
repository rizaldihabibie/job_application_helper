"""Run the job-matching pipeline (J0 to J4) with a clear summary."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import config
from extract_requirements import (
    extract_requirement_set,
    jd_hash,
    load_cached as load_cached_requirements,
    validate_requirement_evidence,
)
from ids import slugify
from match_requirements import (
    build_assessment_set,
    kb_hash,
    load_cached as load_cached_assessments,
    load_kb,
    requirements_hash,
)
from normalize_job import derive_job_slug, normalize_job_text
from render_match_report import (
    DEFAULT_PATH_USED,
    build_match_report,
    render_markdown,
)
from schemas.job import RequirementSet
from schemas.match import MatchReport, MatchStatus
from score_match import score_assessments


def _now() -> str:
    return (
        datetime.now(timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )


def _dump(model) -> str:
    return (
        json.dumps(
            model.model_dump(mode="json"),
            indent=2,
            ensure_ascii=False,
        )
        + "\n"
    )


def temp_output_path(output: Path) -> Path:
    return output.with_name(f"{output.stem}.tmp{output.suffix}")


def remove_if_exists(path: Path) -> None:
    if path.exists():
        path.unlink()


def atomic_write(path: Path, text: str) -> None:
    """Write ``text`` to ``path`` via a sibling temp file + replace."""
    path.parent.mkdir(parents=True, exist_ok=True)
    staged = temp_output_path(path)

    try:
        staged.write_text(text, encoding="utf-8")
        os.replace(staged, path)
    except BaseException:
        remove_if_exists(staged)
        raise


def publish_job(path: Path, text: str, *, force: bool) -> bool:
    """Publish the normalized JD, enforcing immutability without ``force``."""
    if path.is_file():
        current = path.read_text(encoding="utf-8")
        if current == text:
            return False
        if not force:
            raise SystemExit(
                f"Refusing to overwrite {path}: content differs. "
                "Use --force."
            )

    atomic_write(path, text)
    return True


def output_paths(
    candidate: str,
    job: str,
    out_dir: Path | None = None,
) -> dict[str, Path]:
    if out_dir is None:
        return {
            "requirements": config.requirements_path(candidate, job),
            "assessments": config.assessments_path(candidate, job),
            "report_json": config.match_report_json_path(candidate, job),
            "report_md": config.match_report_md_path(candidate, job),
        }

    prefix = f"{candidate}_{job}"
    return {
        "requirements": out_dir / f"{prefix}_requirements.json",
        "assessments": out_dir / f"{prefix}_assessments.json",
        "report_json": out_dir / f"{prefix}_match_report.json",
        "report_md": out_dir / f"{prefix}_match_report.md",
    }


def job_output_path(job: str, out_dir: Path | None = None) -> Path:
    if out_dir is None:
        return config.job_path(job)
    return out_dir / f"{job}.txt"


def resolve_candidate(
    override: str | None,
    kb,
) -> str:
    source = override if override else kb.profile.name
    candidate = slugify(source)
    if not candidate:
        raise SystemExit(
            "Candidate must contain at least one alphanumeric character."
        )
    return candidate


def read_job_text(args: argparse.Namespace) -> str:
    if args.text is not None:
        return args.text

    if args.jd is not None:
        path = Path(args.jd)
        if not path.is_file():
            raise SystemExit(f"Job description not found: {path}")
        return path.read_text(encoding="utf-8")

    raise SystemExit("No job description provided. Use --jd or --text.")


def model_overrides(args: argparse.Namespace) -> dict[str, str]:
    overrides: dict[str, str] = {}
    if args.model:
        overrides["model"] = args.model
    if args.provider:
        overrides["provider"] = args.provider
    return overrides


def log_stage(name: str) -> None:
    print(f"\n=== {name} ===", flush=True)


def summarize(
    *,
    candidate: str,
    job: str,
    requirement_set: RequirementSet,
    assessment_set,
    score,
    paths: dict[str, Path],
    elapsed: float,
) -> None:
    counts = {
        status: sum(
            1
            for assessment in assessment_set.assessments
            if assessment.status is status
        )
        for status in MatchStatus
    }
    overall = "n/a" if score.overall is None else f"{score.overall:.2f}"
    band = score.band or "n/a"
    coverage = (
        "n/a"
        if score.must_have_coverage is None
        else f"{score.must_have_coverage:.2f}"
    )

    print("\n=== Summary ===")
    print(f"Candidate: {candidate}")
    print(f"Job: {job}")
    print(f"Requirements: {len(requirement_set.requirements)}")
    print(
        "Statuses: "
        f"met={counts[MatchStatus.MET]}, "
        f"partially_met={counts[MatchStatus.PARTIALLY_MET]}, "
        f"not_met={counts[MatchStatus.NOT_MET]}, "
        f"unknown={counts[MatchStatus.UNKNOWN]}"
    )
    print(f"Overall: {overall} / 100 ({band})")
    print(f"Gated: {'yes' if score.gated else 'no'}")
    print(f"Must-have coverage: {coverage}")
    print(f"Requirements file: {paths['requirements']}")
    print(f"Assessments file: {paths['assessments']}")
    print(f"Report JSON: {paths['report_json']}")
    print(f"Report Markdown: {paths['report_md']}")
    print(f"Elapsed: {elapsed:.1f}s")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run the job-matching pipeline (J0 to J4).",
    )
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--jd", type=Path, help="Job description file.")
    source.add_argument("--text", help="Job description text.")
    parser.add_argument(
        "--slug",
        help="Explicit job slug; otherwise derived from the JD.",
    )
    parser.add_argument(
        "--kb",
        type=Path,
        default=config.KB_PATH,
        help="Career knowledge base (default: data/career/career_knowledge_base.json).",
    )
    parser.add_argument(
        "--candidate",
        default=None,
        help="Candidate slug override (default: KB profile name).",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=None,
        help="Write every artifact flat into this directory.",
    )
    parser.add_argument("--model", default=None)
    parser.add_argument("--provider", default=None)
    parser.add_argument(
        "--force",
        action="store_true",
        help="Regenerate cached artifacts and overwrite a changed JD.",
    )
    return parser


def main() -> None:
    args = build_parser().parse_args()
    started = time.monotonic()
    overrides = model_overrides(args)
    scoring = config.resolve_scoring_config()

    log_stage("J0: normalize job description")
    kb = load_kb(args.kb)
    candidate = resolve_candidate(args.candidate, kb)
    normalized = normalize_job_text(read_job_text(args))
    if not normalized.strip():
        raise SystemExit("Job description is empty after normalization.")
    job = derive_job_slug(normalized, filename=args.jd, slug=args.slug)
    jd_path = job_output_path(job, args.out_dir)
    changed = publish_job(jd_path, normalized, force=args.force)
    print(f"Candidate: {candidate}")
    print(f"Job slug: {job}")
    print(f"Job file: {jd_path}" + (" (changed)" if changed else " (unchanged)"))

    paths = output_paths(candidate, job, args.out_dir)

    log_stage("J1: extract requirements")
    requirement_set = None
    if not args.force:
        requirement_set = load_cached_requirements(
            paths["requirements"],
            jd_hash(normalized),
            jd_path.name,
        )

    if requirement_set is None:
        profile = config.require_ollama(
            config.resolve_stage(
                "requirement_extraction",
                overrides=overrides,
            )
        )
        requirement_set = extract_requirement_set(
            normalized,
            jd_path.name,
            profile,
        )
        errors = validate_requirement_evidence(requirement_set, normalized)
        if errors:
            print(
                f"Requirement extraction FAILED ({len(errors)} errors):",
                file=sys.stderr,
            )
            for error in errors:
                print(f"- {error}", file=sys.stderr)
            raise SystemExit(1)

        atomic_write(paths["requirements"], _dump(requirement_set))
        print(
            f"Extracted {len(requirement_set.requirements)} requirements "
            f"via {profile.model}"
        )
    else:
        print(f"Reusing cached requirements: {paths['requirements']}")

    log_stage("J2: match requirements to the KB")
    assessment_set = None
    if not args.force:
        assessment_set = load_cached_assessments(
            paths["assessments"],
            requirements_hash(requirement_set),
            kb_hash(kb),
        )

    if assessment_set is None:
        profile = config.require_ollama(
            config.resolve_stage(
                "requirement_matching",
                overrides=overrides,
            )
        )
        assessment_set = build_assessment_set(
            candidate=candidate,
            job=job,
            requirements_file=str(paths["requirements"]),
            kb_file=str(args.kb),
            requirement_set=requirement_set,
            kb=kb,
            profile=profile,
        )
        atomic_write(paths["assessments"], _dump(assessment_set))
        print(
            f"Assessed {len(assessment_set.assessments)} requirements "
            f"via {profile.model}"
        )
    else:
        print(f"Reusing cached assessments: {paths['assessments']}")

    log_stage("J3: score assessments")
    score = score_assessments(
        requirement_set,
        assessment_set.assessments,
        scoring,
    )
    print(f"Overall: {score.overall} / 100 ({score.band})")

    log_stage("J4: build and render the report")
    report = build_match_report(
        candidate=candidate,
        job=job,
        kb_file=str(args.kb),
        jd_file=str(jd_path),
        requirement_set=requirement_set,
        assessment_set=assessment_set,
        score=score,
        generated_at=_now(),
        path_used=DEFAULT_PATH_USED,
        scoring=scoring,
    )
    MatchReport.model_validate(report.model_dump(mode="json"))
    atomic_write(paths["report_json"], _dump(report))
    atomic_write(paths["report_md"], render_markdown(report))
    print(f"Wrote {paths['report_json']}")
    print(f"Wrote {paths['report_md']}")

    summarize(
        candidate=candidate,
        job=job,
        requirement_set=requirement_set,
        assessment_set=assessment_set,
        score=score,
        paths=paths,
        elapsed=time.monotonic() - started,
    )


if __name__ == "__main__":
    main()

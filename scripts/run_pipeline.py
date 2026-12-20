"""Run the full Career Knowledge Base pipeline (stages A–G)."""

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = PROJECT_ROOT / "scripts"
EXTRACTION_DIR = SCRIPTS_DIR / "cv" / "extraction"
KNOWLEDGE_BASE_DIR = SCRIPTS_DIR / "cv" / "knowledge_base"
for path in (PROJECT_ROOT, SCRIPTS_DIR, EXTRACTION_DIR, KNOWLEDGE_BASE_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import config
from extract_cv_text import extract_text_from_pdf
from normalize_cv_text import normalize_text


def run_stage(
    name: str,
    command: list[str],
    env: dict[str, str] | None = None,
) -> None:
    print(f"\n=== {name} ===")
    print("$ " + " ".join(str(part) for part in command))

    result = subprocess.run(
        [str(part) for part in command],
        cwd=PROJECT_ROOT,
        env=env,
    )

    if result.returncode != 0:
        raise SystemExit(
            f"{name} failed with exit code {result.returncode}."
        )


def write_if_changed(path: Path, text: str) -> bool:
    path.parent.mkdir(parents=True, exist_ok=True)

    if path.is_file() and path.read_text(encoding="utf-8") == text:
        return False

    path.write_text(text, encoding="utf-8")
    return True


def stage_convert(pdf_path: Path) -> None:
    print("\n=== Stage A: PDF to text ===")

    if not pdf_path.is_file():
        raise SystemExit(f"CV PDF not found: {pdf_path}")

    text = extract_text_from_pdf(pdf_path)
    changed = write_if_changed(config.CV_TEXT_PATH, text)

    print(
        f"Extracted {len(text)} characters to {config.CV_TEXT_PATH}"
        + (" (changed)" if changed else " (unchanged)")
    )


def stage_normalize() -> None:
    print("\n=== Stage B: normalize CV text ===")

    if not config.CV_TEXT_PATH.is_file():
        raise SystemExit(f"Extracted CV text not found: {config.CV_TEXT_PATH}")

    text = config.CV_TEXT_PATH.read_text(encoding="utf-8")
    normalized = normalize_text(text)
    changed = write_if_changed(config.CV_NORMALIZED_PATH, normalized)

    print(
        f"Normalized {len(normalized)} characters to "
        f"{config.CV_NORMALIZED_PATH}"
        + (" (changed)" if changed else " (unchanged)")
    )


def should_segment(force: bool) -> bool:
    if force:
        return True

    if not config.SEGMENTS_PATH.is_file():
        return True

    if not config.CV_NORMALIZED_PATH.is_file():
        return True

    return (
        config.SEGMENTS_PATH.stat().st_mtime
        < config.CV_NORMALIZED_PATH.stat().st_mtime
    )


def stage_environment(
    model: str | None,
    provider: str | None,
) -> dict[str, str]:
    env = os.environ.copy()

    if model:
        env["KB_MODEL"] = model

    if provider:
        env["KB_PROVIDER"] = provider

    return env


def temp_output_path(output: Path) -> Path:
    return output.with_name(f"{output.stem}.tmp{output.suffix}")


def remove_if_exists(path: Path) -> None:
    if path.exists():
        path.unlink()


def summarize(
    knowledge_base_path: Path,
    segments_path: Path,
    elapsed: float,
) -> None:
    knowledge_base = json.loads(
        knowledge_base_path.read_text(encoding="utf-8")
    )
    segments = json.loads(segments_path.read_text(encoding="utf-8"))
    responsibilities = sum(
        len(experience["responsibilities"])
        for experience in knowledge_base["experiences"]
    )

    print("\n=== Summary ===")
    print(f"Candidate: {knowledge_base['profile']['name']}")
    print(f"Experiences: {len(knowledge_base['experiences'])}")
    print(f"Responsibilities: {responsibilities}")
    print(f"Skills: {len(knowledge_base['skills'])}")
    print(f"Achievements: {len(knowledge_base['achievements'])}")
    print(f"Themes: {len(knowledge_base['themes'])}")
    print(f"Segmentation path: {segments.get('path_used', 'unknown')}")
    print("Validation: PASSED")
    print(f"Output: {knowledge_base_path}")
    print(f"Elapsed: {elapsed:.1f}s")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run the Career Knowledge Base pipeline (A to G).",
    )
    parser.add_argument(
        "--pdf",
        type=Path,
        default=config.CV_PDF_PATH,
    )
    parser.add_argument("--model")
    parser.add_argument("--provider")
    parser.add_argument(
        "--force-resegment",
        action="store_true",
    )
    parser.add_argument(
        "--fallback-only",
        action="store_true",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=config.KB_PATH,
    )
    return parser


def main() -> None:
    args = build_parser().parse_args()
    started = time.monotonic()

    final_output = args.output
    final_output.parent.mkdir(parents=True, exist_ok=True)
    staged_output = temp_output_path(final_output)
    env = stage_environment(args.model, args.provider)

    try:
        stage_convert(args.pdf)
        stage_normalize()

        if should_segment(args.force_resegment):
            command = [
                sys.executable,
                EXTRACTION_DIR / "segment_experiences.py",
                "--cv",
                config.CV_NORMALIZED_PATH,
            ]

            if args.fallback_only:
                command.append("--fallback-only")

            run_stage("Stage C1: segment experiences", command, env)
        else:
            print(
                "\n=== Stage C1: segment experiences ==="
                "\nReusing existing segments."
            )

        run_stage(
            "Stage C2: materialize experiences",
            [
                sys.executable,
                EXTRACTION_DIR / "materialize_experiences.py",
            ],
            env,
        )

        run_stage(
            "Stage D: extract semantics",
            [
                sys.executable,
                EXTRACTION_DIR / "extract_semantics.py",
            ],
            env,
        )

        run_stage(
            "Stage E: normalize semantics",
            [
                sys.executable,
                EXTRACTION_DIR / "normalize_semantics.py",
            ],
            env,
        )

        remove_if_exists(staged_output)
        run_stage(
            "Stage F: assemble knowledge base",
            [
                sys.executable,
                KNOWLEDGE_BASE_DIR / "build_knowledge_base.py",
                "--parsed",
                config.PARSED_EXPERIENCES_PATH,
                "--semantics",
                config.SEMANTICS_NORMALIZED_PATH,
                "--out",
                staged_output,
            ],
            env,
        )

        run_stage(
            "Stage G: validate knowledge base",
            [
                sys.executable,
                KNOWLEDGE_BASE_DIR / "validate_knowledge_base.py",
                "--kb",
                staged_output,
                "--parsed",
                config.PARSED_EXPERIENCES_PATH,
            ],
            env,
        )

        os.replace(staged_output, final_output)

    except BaseException:
        remove_if_exists(staged_output)
        raise

    summarize(
        final_output,
        config.SEGMENTS_PATH,
        time.monotonic() - started,
    )


if __name__ == "__main__":
    main()

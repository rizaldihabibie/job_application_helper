"""Stage C1: AI locates CV sections and experience entry spans.

The model only reports line ranges. Python validates them against the actual
normalized CV. If the model is unavailable or returns invalid spans, the
deterministic fallback is used and the artifact is marked.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from ollama import Client

PROJECT_ROOT = Path(__file__).resolve().parents[3]
SCRIPTS_DIR = Path(__file__).resolve().parents[2]
for path in (PROJECT_ROOT, SCRIPTS_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import config
from schemas.segmentation import (
    Segmentation,
    repair_experiences,
    repair_sections,
    validate_segmentation,
)

from fallback_parsing import build_fallback_segmentation
from normalize_cv_text import finalize_normalized_cv

PROMPT_PATH = config.PROMPTS_DIR / "segment_experiences.md"


def load_prompt_template() -> str:
    return PROMPT_PATH.read_text(encoding="utf-8")


def number_lines(cv_text: str) -> str:
    return "\n".join(
        f"{number:>3} | {line}"
        for number, line in enumerate(cv_text.splitlines(), start=1)
    )


def build_prompt(cv_text: str) -> str:
    template = load_prompt_template()
    return template.replace("{{NUMBERED_CV}}", number_lines(cv_text))


def parse_json_content(content: str) -> str:
    text = content.strip()

    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)

    start = text.find("{")
    end = text.rfind("}")

    if start == -1 or end == -1:
        raise ValueError("Model response does not contain a JSON object")

    return text[start : end + 1]


def call_model(prompt: str, profile: config.ModelProfile) -> str:
    client = Client(timeout=profile.timeout_s)

    response = client.chat(
        model=profile.model,
        messages=[
            {"role": "user", "content": prompt},
            {"role": "assistant", "content": "{"},
        ],
        format=Segmentation.model_json_schema(),
        options={
            "temperature": profile.temperature,
            "num_predict": profile.max_tokens,
        },
    )

    content = response.message.content or ""

    if not content.strip():
        raise ValueError("Model returned an empty response")

    if not content.lstrip().startswith("{"):
        content = "{" + content

    return content


def segment(cv_text: str, profile: config.ModelProfile) -> Segmentation:
    prompt = build_prompt(cv_text)
    content = call_model(prompt, profile)

    return Segmentation.model_validate_json(parse_json_content(content))


def write_segmentation(segmentation: Segmentation, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            segmentation.model_dump(mode="json"),
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Locate CV sections and experience spans with AI."
    )
    parser.add_argument(
        "--cv",
        type=Path,
        default=None,
        help="Normalized CV file (defaults to data/raw/cv_normalized.txt).",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=config.SEGMENTS_PATH,
        help="Where to write the segmentation JSON.",
    )
    parser.add_argument(
        "--fallback-only",
        action="store_true",
        help="Skip the model and use deterministic heuristics.",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Fail instead of falling back when AI segmentation is invalid.",
    )
    return parser


def default_cv_path() -> Path:
    finalized = sorted(config.RAW_DIR.glob("cv_normalized_*.txt"))

    if len(finalized) == 1:
        return finalized[0]

    return config.CV_NORMALIZED_PATH


def main() -> None:
    args = build_parser().parse_args()

    cv_path = args.cv or default_cv_path()

    if not cv_path.exists():
        raise SystemExit(f"Normalized CV not found: {cv_path}")

    cv_text = cv_path.read_text(encoding="utf-8")
    line_count = len(cv_text.splitlines())

    if args.fallback_only:
        segmentation = build_fallback_segmentation(
            cv_text,
            reason="--fallback-only",
        )
    else:
        try:
            profile = config.require_ollama(config.resolve_stage("segmentation"))
            segmentation = segment(cv_text, profile)
            segmentation.warnings = repair_sections(
                segmentation,
                cv_text.splitlines(),
            )
            segmentation.warnings.extend(repair_experiences(segmentation))
            errors = validate_segmentation(segmentation, line_count)

            if errors:
                raise ValueError("invalid segmentation: " + "; ".join(errors))

            segmentation.path_used = "ai"
            segmentation.fallback_reason = None
        except Exception as error:
            if args.strict:
                raise

            print(
                f"[warn] AI segmentation failed; using fallback: "
                f"{type(error).__name__}: {error}",
                file=sys.stderr,
            )

            segmentation = build_fallback_segmentation(
                cv_text,
                reason=f"{type(error).__name__}: {error}",
            )

    final_cv_path = finalize_normalized_cv(
        segmentation.candidate_name,
        cv_path,
    )
    segmentation.source_file = final_cv_path.name

    write_segmentation(segmentation, args.out)

    print(f"Candidate: {segmentation.candidate_name}")
    print(f"Path used: {segmentation.path_used}")
    print(f"Sections: {len(segmentation.sections)}")
    print(f"Experiences: {len(segmentation.experiences)}")
    print(f"Normalized CV: {final_cv_path}")
    print(f"Written to: {args.out}")

    if segmentation.fallback_reason:
        print(f"Fallback reason: {segmentation.fallback_reason}")

    for warning in segmentation.warnings:
        print(f"Warning: {warning}")


if __name__ == "__main__":
    main()

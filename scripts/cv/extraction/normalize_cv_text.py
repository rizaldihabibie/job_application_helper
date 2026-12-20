import re
import shutil
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
SCRIPTS_DIR = Path(__file__).resolve().parents[2]
for path in (PROJECT_ROOT, SCRIPTS_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import config

INPUT_PATH = PROJECT_ROOT / "data" / "raw" / "cv_pdftotext.txt"
OUTPUT_PATH = config.CV_NORMALIZED_PATH


def normalize_text(text: str) -> str:
    text = text.replace("\u200b", "")
    text = text.replace("\ufeff", "")

    # Remove escaped characters if they exist.
    text = text.replace("\\@", "@")
    text = text.replace("\\+", "+")
    text = text.replace("\\-", "-")

    lines = []

    for line in text.splitlines():
        # Collapse horizontal whitespace.
        line = re.sub(r"[ \t]+", " ", line)

        # Remove whitespace around the line.
        line = line.strip()

        if line:
            lines.append(line)

    return "\n".join(lines)


def finalize_normalized_cv(
    candidate_name: str,
    source_path: Path = OUTPUT_PATH,
) -> Path:
    destination = config.normalized_cv_path(candidate_name)

    if source_path.resolve() == destination.resolve():
        return destination

    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source_path, destination)

    return destination


def main():
    if not INPUT_PATH.exists():
        raise FileNotFoundError(f"Input file not found: {INPUT_PATH}")

    text = INPUT_PATH.read_text(encoding="utf-8")

    normalized_text = normalize_text(text)

    OUTPUT_PATH.write_text(
        normalized_text,
        encoding="utf-8",
    )

    print(f"Normalized text written to: {OUTPUT_PATH}")
    print(f"Total characters: {len(normalized_text)}")


if __name__ == "__main__":
    main()
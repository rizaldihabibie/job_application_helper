"""Extract CV text from PDF, preferring pdftotext and falling back to pypdf."""

import shutil
import subprocess
from pathlib import Path

from pypdf import PdfReader

PROJECT_ROOT = Path(__file__).resolve().parents[3]
CV_PATH = PROJECT_ROOT / "data" / "raw" / "cv.pdf"
OUTPUT_PATH = PROJECT_ROOT / "data" / "raw" / "cv_pdftotext.txt"


def has_pdftotext() -> bool:
    return shutil.which("pdftotext") is not None


def extract_with_pdftotext(pdf_path: Path) -> str:
    result = subprocess.run(
        [
            "pdftotext",
            "-layout",
            str(pdf_path),
            "-",
        ],
        capture_output=True,
        text=True,
        check=True,
    )

    return result.stdout


def extract_with_pypdf(pdf_path: Path) -> str:
    reader = PdfReader(str(pdf_path))
    pages = []

    for page in reader.pages:
        text = page.extract_text(extraction_mode="layout") or ""
        pages.append(text)

    return "\n".join(pages)


def normalize_pdf_text(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = [line.rstrip() for line in text.split("\n")]
    normalized = "\n".join(lines).strip("\n")

    return normalized + "\n" if normalized else ""


def extract_text_from_pdf(pdf_path: Path) -> str:
    if has_pdftotext():
        try:
            return normalize_pdf_text(extract_with_pdftotext(pdf_path))
        except (OSError, subprocess.CalledProcessError):
            pass

    return normalize_pdf_text(extract_with_pypdf(pdf_path))


def main():
    if not CV_PATH.exists():
        raise FileNotFoundError(f"CV not found: {CV_PATH}")

    print(f"Extracting text from: {CV_PATH}")

    text = extract_text_from_pdf(CV_PATH)

    OUTPUT_PATH.write_text(text, encoding="utf-8")

    print(f"Extracted text written to: {OUTPUT_PATH}")
    print(f"Total characters extracted: {len(text)}")


if __name__ == "__main__":
    main()

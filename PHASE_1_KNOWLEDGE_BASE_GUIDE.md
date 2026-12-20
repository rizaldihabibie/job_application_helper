# Phase 1 — Creating the Career Knowledge Base

This guide runs the Knowledge Base pipeline end to end: CV PDF in, validated
`CareerKnowledgeBase` JSON out.

## Input and output

| Item | Path |
| --- | --- |
| Input CV | `data/raw/cv.pdf` |
| Final KB | `data/career/career_knowledge_base.json` |
| Validated evidence source | `data/raw/cv_normalized_<candidate>.txt` |
| Working normalized CV | `data/raw/cv_normalized.txt` |

Intermediate artifacts are written under `data/processed/` and are reused on
later runs.

## Prerequisites

- Python 3.14+ and `uv`
- Ollama running locally
- The Omnicoder model pulled

```bash
uv sync
ollama pull carstenuhlig/omnicoder-2-9b:latest
```

If Ollama is not already running:

```bash
ollama serve
```

Put the source CV at `data/raw/cv.pdf`.

## Run the pipeline

```bash
KB_PROFILE=ollama-omnicoder uv run python scripts/run_build_kb.py
```

Or pass the model explicitly:

```bash
uv run python scripts/run_build_kb.py \
  --model carstenuhlig/omnicoder-2-9b:latest \
  --provider ollama
```

The default profile (`opencode-default`) is not runnable from Python yet, so
use the Ollama profile or the explicit flags.

The first run calls the model once per responsibility (about 3–4 minutes for
the current CV). Later runs reuse cached segments and semantics and finish in
under a second.

## What the stages do

| Stage | Action | Main artifact |
| --- | --- | --- |
| A | Extract text from the PDF | `data/raw/cv_pdftotext.txt` |
| B | Normalize the CV text | `data/raw/cv_normalized.txt` |
| C1 | LLM locates sections and experiences | `data/processed/experience_segments.json` |
| C2 | Materialize exact text slices and deterministic fields | `data/processed/parsed_experiences.json` |
| D | LLM extracts per-responsibility semantics | `data/processed/semantic_extractions.json` |
| E | Normalize technologies and achievements | `data/processed/semantic_extractions_normalized.json` |
| F | Assemble the KB | `data/career/career_knowledge_base.json` |
| G | Validate the KB | terminal output |

The final publish is atomic: a failed run does not overwrite the existing KB.

## Verify the result

```bash
uv run python scripts/validate_knowledge_base.py
```

Expected:

```text
Validation PASSED.
```

Useful checks:

- `profile.name` matches the first line of the normalized CV.
- Every responsibility and skill has non-empty evidence.
- Every `source_file` matches `cv_normalized_<candidate>.txt`.
- No dates, companies, or metrics were invented.

A quick summary:

```bash
uv run python - <<'PY'
import json
from pathlib import Path

kb = json.loads(Path("data/career/career_knowledge_base.json").read_text())
responsibilities = sum(len(e["responsibilities"]) for e in kb["experiences"])
print(kb["profile"]["name"])
print("experiences:", len(kb["experiences"]))
print("responsibilities:", responsibilities)
print("skills:", len(kb["skills"]))
print("achievements:", len(kb["achievements"]))
print("themes:", len(kb["themes"]))
PY
```

## Re-runs and options

- `--pdf PATH` — use a different PDF.
- `--output PATH` — write the KB somewhere else.
- `--force-resegment` — ignore the segmentation cache and call C1 again.
- `--fallback-only` — skip the C1 LLM call and use the deterministic fallback;
  stage D still uses the model.

To rebuild from scratch, remove the relevant cached artifacts under
`data/processed/` and rerun. Do not edit the KB by hand; fix the source or
rerun the pipeline.

## Troubleshooting

| Problem | Fix |
| --- | --- |
| `only supports the 'ollama' provider` | Set `KB_PROFILE=ollama-omnicoder` or pass `--provider ollama`. |
| Ollama connection error | Start Ollama and confirm `ollama list`. |
| Model not found | `ollama pull carstenuhlig/omnicoder-2-9b:latest` |
| Validation failed | Read the reported evidence/ID/date errors and rerun; do not patch the KB manually. |
| Stale segmentation | Rerun with `--force-resegment`. |
| `pdftotext` missing | The pipeline automatically falls back to `pypdf`. |

## Acceptance checklist

- [ ] Pipeline finishes with `Validation: PASSED`.
- [ ] `profile.name` is the correct candidate.
- [ ] Every evidence `original_text` is present in the normalized CV.
- [ ] The KB contains the expected experiences, responsibilities, skills,
      achievements, and themes.
- [ ] `data/career/career_knowledge_base.json` is the artifact you want to keep.

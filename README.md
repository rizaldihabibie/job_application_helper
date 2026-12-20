# AI Job Automation — Career Knowledge Base

Turn a CV PDF into a validated, evidence-backed Career Knowledge Base (KB) that
later stages use for job matching and tailored CVs.

See [`PHASE_1_KNOWLEDGE_BASE_GUIDE.md`](PHASE_1_KNOWLEDGE_BASE_GUIDE.md) for the
step-by-step Phase 1 runbook.

## Pipeline

`scripts/run_build_kb.py` runs the staged pipeline end to end:

1. Extract CV text from the PDF.
2. Normalize the text (`cv_normalized_<candidate>.txt`).
3. Segment sections and experiences with the configured LLM (C1).
4. Materialize exact text slices and deterministic fields (C2).
5. Extract per-responsibility semantics.
6. Normalize technologies and achievements.
7. Assemble and validate `data/career/career_knowledge_base.json`.

Every claim in the KB is traceable to an exact substring of the normalized CV.
The assembler is deterministic; the LLM is used only for interpretation.

## Setup

```bash
uv sync
```

The default profile (`opencode-default`) is a placeholder until a Python-side
OpenCode client exists. To run locally with Ollama:

```bash
KB_PROFILE=ollama-omnicoder uv run python scripts/run_build_kb.py
```

Or pass the model explicitly:

```bash
uv run python scripts/run_build_kb.py \
  --model carstenuhlig/omnicoder-2-9b:latest \
  --provider ollama
```

The local Omnicoder model is a thinking model; the pipeline supplies the
required assistant prefill internally.

Useful flags:

- `--pdf PATH` — input PDF (default `data/raw/cv.pdf`).
- `--output PATH` — KB output (default `data/career/career_knowledge_base.json`).
- `--force-resegment` — ignore a reusable segmentation cache.
- `--fallback-only` — skip the LLM segmentation call and use the deterministic
  fallback.

## PDF text extraction

The extractor prefers `pdftotext -layout`. If `pdftotext` is unavailable or
fails, it falls back to `pypdf` in layout mode. Both paths write
`data/raw/cv_pdftotext.txt`, which stage B normalizes.

`pypdf` layout extraction is coarser than `pdftotext` (spacing and some line
breaks differ), but stage B collapses whitespace and the segmentation prompt
works on normalized lines. The fallback is covered by tests against the real
`data/raw/cv.pdf`.

## Retired extraction path

The earlier single-call, whole-CV extraction scripts and prompts were removed
during the post-M4 cleanup. `scripts/run_build_kb.py` is the only extraction
pipeline; the corresponding design history remains in the plan documents.

## Job matching

`scripts/run_build_kb.py` runs the job-matching pipeline end to end:

1. Normalize a job description to `data/jobs/<job-slug>.txt` (J0).
2. Extract requirements with Python-owned IDs and verbatim JD excerpts (J1).
3. Map requirements to KB node IDs and resolve their evidence (J2).
4. Score deterministically, including the must-have gate (J3).
5. Render `data/reports/<candidate>_<job>_match_report.json` and `.md` (J4).

```bash
KB_PROFILE=ollama-omnicoder uv run python scripts/run_build_kb.py \
  --jd path/to/job.txt \
  --slug backend-engineer
```

Use `--text` instead of `--jd` for pasted text. Requirements and assessments are
cached by input hash; pass `--force` to regenerate them.

### Independence from tailored CVs

Job matching depends only on the KB and the JD. It never imports doc 03 modules
(`schemas.tailored`, `schemas.traceability`, `select_content`, `rewrite_cv`,
`validate_tailored_cv`, `render_cv`, `validate_pdf`, `generate_cv`) and never
reads or writes `data/tailored/`. Tailored CV generation may consume the match
report, but the dependency is one-way. `tests/test_independence.py` enforces this
with an import-graph scan and a read-path spy.

## Tests

```bash
uv run pytest
```

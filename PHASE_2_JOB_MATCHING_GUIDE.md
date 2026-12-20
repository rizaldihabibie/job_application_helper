# Phase 2 — Job Matching and Explainable Scoring

This guide runs the Job Matching pipeline end to end: a validated Career
Knowledge Base plus a job description in, an explainable `MatchReport` JSON and
Markdown out.

## Input and output

| Item | Path |
| --- | --- |
| Input KB (from Phase 1) | `data/career/career_knowledge_base.json` |
| Input job description | pasted text or any `.txt` file |
| Normalized JD | `data/jobs/<job-slug>.txt` |
| Structured requirements | `data/processed/<candidate>_<job>_requirements.json` |
| Per-requirement assessments | `data/processed/<candidate>_<job>_assessments.json` |
| Final report (machine) | `data/reports/<candidate>_<job>_match_report.json` |
| Final report (human) | `data/reports/<candidate>_<job>_match_report.md` |

`<candidate>` is the slug of `KB.profile.name` (override with `--candidate`).
`<job>` is the derived slug (override with `--slug`). Intermediate artifacts are
cached and reused on later runs.

## Prerequisites

- Python 3.14+ and `uv`
- Ollama running locally
- The Omnicoder model pulled
- A validated KB from Phase 1

```bash
uv sync
ollama pull carstenuhlig/omnicoder-2-9b:latest
```

If Ollama is not already running:

```bash
ollama serve
```

Confirm the KB is valid before matching:

```bash
uv run python scripts/validate_knowledge_base.py
```

## Run the pipeline

```bash
KB_PROFILE=ollama-omnicoder uv run python scripts/run_build_kb.py \
  --jd path/to/job.txt \
  --slug backend-engineer
```

Use `--text` instead of `--jd` for pasted text:

```bash
KB_PROFILE=ollama-omnicoder uv run python scripts/run_build_kb.py \
  --text "We are hiring a backend engineer..." \
  --slug backend-engineer
```

Or pass the model explicitly:

```bash
uv run python scripts/run_build_kb.py \
  --jd path/to/job.txt \
  --model carstenuhlig/omnicoder-2-9b:latest \
  --provider ollama
```

The default profile (`opencode-default`) is not runnable from Python yet, so use
the Ollama profile or the explicit flags.

The first run calls the model for J1 and J2 (a few minutes depending on the JD).
Later runs reuse cached requirements and assessments and finish quickly; J3 and
J4 are deterministic.

## What the stages do

| Stage | Action | Main artifact |
| --- | --- | --- |
| J0 | Normalize the JD and derive `<job-slug>` | `data/jobs/<job-slug>.txt` |
| J1 | LLM extracts requirements; Python assigns IDs and verifies verbatim excerpts | `..._requirements.json` |
| J2 | LLM cites KB node IDs; Python resolves evidence and rejects unknown IDs | `..._assessments.json` |
| J3 | Deterministic scoring, including the must-have gate | in-memory `ScoreBreakdown` |
| J4 | Assemble and render the report (JSON + Markdown) | `..._match_report.json` / `.md` |

Scoring is Python-only: the AI returns `status`/`confidence`/`reasoning` and
never a numeric score. Every score component traces back to a verbatim JD
excerpt and one or more KB evidence items.

The final publish is atomic: a failed stage does not overwrite existing artifacts.

## Verify the result

The report is validated against the schema when it is written. A successful run
prints a summary like:

```text
=== Summary ===
Candidate: <candidate>
Job: <job>
Requirements: <n>
Statuses: met=..., partially_met=..., not_met=..., unknown=...
Overall: <score> / 100 (<band>)
Gated: yes|no
Must-have coverage: <0-1>
```

A quick summary from the saved report:

```bash
uv run python - <<'PY'
import json
from pathlib import Path

path = Path("data/reports/<candidate>_<job>_match_report.json")
report = json.loads(path.read_text())
score = report["score"]
print(report["candidate"], "->", report["job"])
print("requirements:", len(report["assessments"]))
print("overall:", score["overall"], "band:", score["band"])
print("raw_overall:", score["raw_overall"], "gated:", score["gated"])
print("must_have_coverage:", score["must_have_coverage"])
print("strengths:", len(report["strengths"]))
print("gaps:", len(report["gaps"]))
PY
```

Useful checks:

- `candidate` matches the KB profile (slugified).
- Every assessment has a non-empty `reasoning`.
- Every `matched_nodes` entry cites an existing KB node ID and its
  `supporting_text` is KB evidence.
- `unknown` requirements are reported separately and excluded from the score.
- The report records the scoring knobs and resolved model config used.

Run the test suite (includes offline fixture coverage of every status and the
gate):

```bash
uv run pytest
```

## Re-runs and options

- `--jd PATH` — read the JD from a file.
- `--text TEXT` — pass the JD directly.
- `--slug SLUG` — set the job slug instead of deriving it.
- `--kb PATH` — use a different KB (default `data/career/career_knowledge_base.json`).
- `--candidate SLUG` — override the candidate slug (default from the KB).
- `--out-dir DIR` — write every artifact flat into one directory.
- `--model NAME` / `--provider NAME` — override the stage model/provider.
- `--force` — regenerate cached requirements/assessments and overwrite a changed
  JD.

Scoring knobs can be tuned without code changes and are recorded in the report:

| Env var | Default |
| --- | --- |
| `JM_MUST_HAVE_THRESHOLD` | `0.5` |
| `JM_MUST_HAVE_CAP` | `49.0` |
| `JM_STRONG_BAND` | `75.0` |
| `JM_MODERATE_BAND` | `50.0` |
| `JM_BATCH_SIZE` | `8` |

To rebuild from scratch, remove the relevant cached artifacts under
`data/processed/` and rerun with `--force`. Do not edit the report by hand; fix
the inputs or rerun the pipeline.

## Troubleshooting

| Problem | Fix |
| --- | --- |
| `only supports the 'ollama' provider` | Set `KB_PROFILE=ollama-omnicoder` or pass `--provider ollama`. |
| Ollama connection error | Start Ollama and confirm `ollama list`. |
| Model not found | `ollama pull carstenuhlig/omnicoder-2-9b:latest` |
| `Job description not found` | Check the `--jd` path. |
| `Job description is empty after normalization` | Provide non-empty JD text. |
| `Refusing to overwrite ... content differs` | The JD changed; rerun with `--force`. |
| Validation failed (evidence/IDs/status) | Read the reported error and rerun; do not patch the report manually. |
| Stale requirements/assessments | Rerun with `--force`. |
| KB not found | Run Phase 1 first; confirm the `--kb` path. |

## Acceptance checklist

- [ ] `run_build_kb.py` exits 0 and prints the summary.
- [ ] `candidate` matches the KB profile.
- [ ] Every requirement has exactly one assessment.
- [ ] Every cited KB node ID resolves and its `supporting_text` is real evidence.
- [ ] `overall`/`band`/`gated`/`must_have_coverage` match the breakdown and the
      contributions re-sum to `raw_overall`.
- [ ] Both `data/reports/<candidate>_<job>_match_report.json` and `.md` are
      produced and are the artifacts you want to keep.
- [ ] Matching never reads `data/tailored/` (Phase 3 independence).

# Match Report — rizaldi-habibie → backend-engineer

- **KB:** data/career/career_knowledge_base.json
- **JD:** data/jobs/backend-engineer.txt
- **Generated:** 2026-11-29T00:00:00Z
- **Path:** extract=ai,match=ai
- **Model (extraction):** carstenuhlig/omnicoder-2-9b:latest (ollama)
- **Model (matching):** carstenuhlig/omnicoder-2-9b:latest (ollama)

## Score

- **Overall:** 64.29 / 100 (moderate)
- **Raw overall:** 64.29
- **Must-have coverage:** 0.5
- **Must-have gate:** not triggered (threshold 0.5, cap 49.0)
- **Gated:** no

### By category

| Group | Score |
| --- | ---: |
| domain | 100.0 |
| skill | 50.0 |
| soft | 0.0 |

### By importance

| Group | Score |
| --- | ---: |
| must_have | 75.0 |
| nice_to_have | 0.0 |

## Strengths

- Requirement req-auth. — Built a centralized OAuth2 identity provider.

## Gaps

- Partially met: Requirement req-k8s. — Limited Kubernetes operator work.
- Not met: Requirement req-docs. — No documentation samples.

## Unknown

- req-visa

## Requirements

### req-auth — met

- **Importance:** must_have
- **Confidence:** high
- **Reasoning:** Grounded in the cited evidence.
- **Matched nodes:**
  - `pos-req-auth` (responsibility): "Built a centralized OAuth2 identity provider."
- **Gaps:** none

### req-k8s — partially_met

- **Importance:** must_have
- **Confidence:** high
- **Reasoning:** Some container experience, no operator ownership.
- **Matched nodes:**
  - `pos-req-k8s` (responsibility): "Ran containerized workloads."
- **Gaps:** Limited Kubernetes operator work.

### req-docs — not_met

- **Importance:** nice_to_have
- **Confidence:** high
- **Reasoning:** No writing evidence in the KB.
- **Matched nodes:** none
- **Gaps:** No documentation samples.

### req-visa — unknown

- **Importance:** must_have
- **Confidence:** high
- **Reasoning:** Work authorization is not in the KB.
- **Matched nodes:** none
- **Gaps:** none

## Contributions

| Requirement | Weight | Coverage | Contribution |
| --- | ---: | ---: | ---: |
| req-auth | 3.0 | 1.0 | 3.0 |
| req-k8s | 3.0 | 0.5 | 1.5 |
| req-docs | 1.0 | 0.0 | 0.0 |
| req-visa | 3.0 | n/a | n/a |
